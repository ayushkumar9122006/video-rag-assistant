import time

import pytest
from sqlalchemy import text

from app import worker
from app.config import get_settings
from app.database.models import Job
from app.errors import AppError
from app.jobs import queue


def get(db, job_id):
    with db() as s:
        return s.get(Job, job_id)


def add(db, key="k", kind="demo"):
    with db() as s:
        return queue.enqueue(s, kind, {"n": 1}, key).id


def sql(db, statement):
    with db() as s:
        s.execute(text(statement))


@pytest.fixture
def handler(monkeypatch):
    """Install a job handler and record permanent failures."""
    failures = []

    def install(fn):
        table = {"demo": (fn, lambda payload, code, message: failures.append(code))}
        monkeypatch.setattr(worker, "handlers", lambda: table)
        return failures

    return install


def test_success_records_progress(db, handler):
    handler(lambda payload, report: report("half", 0.5))
    job_id = add(db)
    assert worker.run_once() is True
    job = get(db, job_id)
    assert (job.status, job.progress, job.attempts) == ("succeeded", 1.0, 1)
    assert worker.run_once() is False


def test_enqueue_deduplicates_only_unfinished_jobs(db, handler):
    handler(lambda payload, report: None)
    first = add(db)
    assert add(db) == first
    worker.run_once()
    assert add(db) != first


def test_crash_is_retried_then_fails_permanently(db, handler):
    def crash(payload, report):
        raise RuntimeError("secret detail")

    failures = handler(crash)
    job_id = add(db)
    for attempt in (1, 2, 3):
        assert worker.run_once()
        assert get(db, job_id).attempts == attempt
        sql(db, "UPDATE jobs SET run_after = now()")
    job = get(db, job_id)
    assert (job.status, job.error_code) == ("failed", "internal_error")
    assert "secret detail" not in job.error_message
    assert failures == ["internal_error"]


def test_known_error_is_not_retried(db, handler):
    def reject(payload, report):
        raise AppError("bad_input", "No.", 422)

    failures = handler(reject)
    job_id = add(db)
    worker.run_once()
    assert get(db, job_id).status == "failed"
    assert failures == ["bad_input"]


def test_temporary_error_waits_before_retry(db, handler):
    def busy(payload, report):
        raise AppError("busy", "Later.", 503)

    handler(busy)
    job_id = add(db)
    worker.run_once()
    assert get(db, job_id).status == "queued"
    assert worker.run_once() is False  # backing off


def test_job_of_a_dead_worker_is_recovered(db, handler):
    handler(lambda payload, report: None)
    job_id = add(db)
    with db() as s:
        queue.claim(s)
    assert worker.run_once() is False  # still leased
    sql(db, "UPDATE jobs SET lease_expires_at = now() - interval '1 second'")
    assert worker.run_once() is True
    job = get(db, job_id)
    assert (job.status, job.attempts) == ("succeeded", 2)


def test_dead_worker_on_last_attempt_fails_the_job(db, handler):
    failures = handler(lambda payload, report: None)
    job_id = add(db)
    with db() as s:
        queue.claim(s)
    sql(db, "UPDATE jobs SET lease_expires_at = now() - interval '1 second', attempts = 3")
    worker.run_once()
    assert get(db, job_id).error_code == "worker_lost"
    assert failures == ["worker_lost"]


def test_stale_worker_cannot_report_after_losing_its_lease(db):
    job_id = add(db)
    with db() as s:
        queue.claim(s)
    sql(db, "UPDATE jobs SET attempts = 2")
    with pytest.raises(queue.LeaseLost), db() as s:
        queue.succeed(s, job_id, 1)
    assert get(db, job_id).status == "running"


def test_two_workers_never_claim_the_same_job(db):
    add(db, "a")
    add(db, "b")
    with db() as one, db() as two:
        assert queue.claim(one).id != queue.claim(two).id


def test_enqueue_keeps_working_on_a_long_lived_connection(db):
    """PostgreSQL switches to a generic plan after a few uses of a prepared statement."""
    with db() as s:
        for i in range(25):
            queue.enqueue(s, "demo", {}, f"key{i}")


def test_lease_is_renewed_while_a_handler_is_silent(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "job_lease_s", 1)
    held = []

    def slow(payload, report):
        time.sleep(1.6)
        with db() as s:
            held.append(queue.claim(s) is None)

    monkeypatch.setattr(worker, "handlers", lambda: {"demo": (slow, lambda *_: None)})
    job_id = add(db)
    worker.run_once()
    assert held == [True]
    with db() as s:
        assert s.get(Job, job_id).status == "succeeded"
