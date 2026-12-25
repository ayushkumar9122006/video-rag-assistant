"""Worker process: python -m app.worker"""

import logging
import signal
import socket
import threading
from collections.abc import Callable
from typing import Any

from app.config import get_settings
from app.database.models import Job
from app.database.session import session_scope
from app.errors import AppError
from app.jobs import queue
from app.logging import configure_logging
from app.services import ingest

log = logging.getLogger(__name__)

Report = Callable[[str, float], None]
Handler = Callable[[dict[str, Any], Report], None]
FailureHook = Callable[[dict[str, Any], str, str], None]


def handlers() -> dict[str, tuple[Handler, FailureHook]]:
    return {"ingest": (ingest.run, ingest.on_failure)}


def _finish_failed(job: Job, code: str, message: str, *, retry: bool) -> None:
    with session_scope() as session:
        again = queue.fail(session, job, code, message, retry=retry)
    if not again and job.kind in handlers():
        handlers()[job.kind][1](job.payload, code, message)


def run_once() -> bool:
    """Process one job. Returns False if there was nothing to do."""
    with session_scope() as session:
        dead = queue.expired_without_attempts(session)
    for abandoned in dead:
        _finish_failed(abandoned, "worker_lost", "Processing stopped unexpectedly.", retry=False)
    with session_scope() as session:
        job = queue.claim(session)
    if job is None:
        return False

    def report(stage: str, progress: float) -> None:
        with session_scope() as s:
            queue.report(s, job.id, job.attempts, stage, progress)

    fields = {"job_id": job.id, "kind": job.kind, "attempt": job.attempts}
    log.info("job started", extra={"fields": fields})
    try:
        if job.kind not in handlers():
            raise AppError("unknown_job", f"No handler for {job.kind!r}.")
        handlers()[job.kind][0](job.payload, report)
        with session_scope() as session:
            queue.succeed(session, job.id, job.attempts)
        log.info("job succeeded", extra={"fields": fields})
    except queue.LeaseLost:
        log.warning("job lease lost", extra={"fields": fields})
    except AppError as exc:
        # Known failures are permanent unless marked temporary (5xx).
        log.warning("job failed", extra={"fields": fields | {"code": exc.code}})
        _finish_failed(job, exc.code, exc.message, retry=exc.status >= 500)
    except Exception:
        log.exception("job crashed", extra={"fields": fields})
        _finish_failed(job, "internal_error", "Processing failed. See the worker log.", retry=True)
    return True


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    name = socket.gethostname()

    def heartbeat() -> None:
        while not stop.is_set():
            try:
                with session_scope() as session:
                    queue.beat(session, name)
            except Exception:
                log.warning("heartbeat failed")
            stop.wait(10)

    threading.Thread(target=heartbeat, daemon=True).start()
    log.info("worker started")
    while not stop.is_set():
        try:
            busy = run_once()
        except Exception:
            log.exception("worker loop error")
            busy = False
        if not busy:
            stop.wait(settings.worker_poll_s)
    log.info("worker stopped")


if __name__ == "__main__":
    main()
