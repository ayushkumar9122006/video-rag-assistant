"""A durable job queue in PostgreSQL.

A running job holds a lease. If its worker dies the lease expires and another worker claims it.
Every write by a worker is conditional on its attempt number, so a worker that lost its lease
cannot overwrite the result of the one that replaced it.
"""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import Job, WorkerHeartbeat


class LeaseLost(Exception):
    """Another worker now owns this job."""


def _lease() -> Any:
    return func.now() + timedelta(seconds=get_settings().job_lease_s)


def enqueue(session: Session, kind: str, payload: dict[str, Any], dedupe_key: str) -> Job:
    """Add a job, or return the unfinished one with the same key."""
    job_id = session.scalar(
        insert(Job)
        .values(
            kind=kind,
            payload=payload,
            dedupe_key=dedupe_key,
            status="queued",
            progress=0.0,
            attempts=0,
            max_attempts=get_settings().job_max_attempts,
        )
        .on_conflict_do_nothing(
            index_elements=["dedupe_key"],
            # Literal, not bound: PostgreSQL cannot match bound values to a partial index once it
            # reuses a generic plan, and the statement would start failing.
            index_where=text("status IN ('queued', 'running')"),
        )
        .returning(Job.id)
    )
    if job_id is None:
        return session.scalars(
            select(Job).where(Job.dedupe_key == dedupe_key, Job.status.in_(["queued", "running"]))
        ).one()
    return session.get_one(Job, job_id)


def claim(session: Session) -> Job | None:
    """Take the oldest runnable job, including one whose lease has expired."""
    job = session.scalars(
        select(Job)
        .where(
            Job.attempts < Job.max_attempts,
            or_(
                and_(Job.status == "queued", Job.run_after <= func.now()),
                and_(Job.status == "running", Job.lease_expires_at < func.now()),
            ),
        )
        .order_by(Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).first()
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    job.lease_expires_at = _lease()
    session.flush()
    session.refresh(job)
    return job


def expired_without_attempts(session: Session) -> list[Job]:
    """Jobs whose last allowed attempt died without reporting."""
    return list(
        session.scalars(
            select(Job)
            .where(
                Job.status == "running",
                Job.lease_expires_at < func.now(),
                Job.attempts >= Job.max_attempts,
            )
            .with_for_update(skip_locked=True)
        )
    )


def _owned_update(session: Session, job_id: int, attempt: int, **values: Any) -> None:
    result = session.execute(
        update(Job)
        .where(Job.id == job_id, Job.attempts == attempt, Job.status == "running")
        .values(**values)
    )
    if result.rowcount != 1:  # type: ignore[attr-defined]
        raise LeaseLost(job_id)


def report(session: Session, job_id: int, attempt: int, stage: str, progress: float) -> None:
    """Record progress and extend the lease."""
    _owned_update(
        session, job_id, attempt, stage=stage, progress=progress, lease_expires_at=_lease()
    )


def renew(session: Session, job_id: int, attempt: int) -> None:
    """Extend the lease without reporting progress."""
    _owned_update(session, job_id, attempt, lease_expires_at=_lease())


def succeed(session: Session, job_id: int, attempt: int) -> None:
    _owned_update(
        session,
        job_id,
        attempt,
        status="succeeded",
        stage="done",
        progress=1.0,
        finished_at=func.now(),
        lease_expires_at=None,
        error_code=None,
        error_message=None,
    )


def fail(session: Session, job: Job, code: str, message: str, *, retry: bool) -> bool:
    """Record a failure. Returns True if the job will run again."""
    again = retry and job.attempts < job.max_attempts
    values: dict[str, Any] = {
        "error_code": code,
        "error_message": message[:2000],
        "lease_expires_at": None,
    }
    if again:
        values |= {
            "status": "queued",
            "run_after": func.now() + timedelta(seconds=5 * 2**job.attempts),
        }
    else:
        values |= {"status": "failed", "finished_at": func.now()}
    _owned_update(session, job.id, job.attempts, **values)
    return again


def beat(session: Session, name: str) -> None:
    session.execute(
        insert(WorkerHeartbeat)
        .values(name=name, seen_at=func.now())
        .on_conflict_do_update(index_elements=["name"], set_={"seen_at": func.now()})
    )


def last_heartbeat_age(session: Session) -> timedelta | None:
    row: tuple[datetime, datetime] | None = session.execute(
        select(func.now(), WorkerHeartbeat.seen_at)
        .order_by(WorkerHeartbeat.seen_at.desc())
        .limit(1)
    ).first()
    return row[0] - row[1] if row else None
