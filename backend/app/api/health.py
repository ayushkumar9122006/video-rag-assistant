import tempfile
from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import text

from app.api.deps import Config
from app.database.session import session_scope
from app.jobs.queue import last_heartbeat_age

router = APIRouter(prefix="/health", tags=["health"])
WORKER_STALE_S = 30


class Live(BaseModel):
    status: Literal["ok"] = "ok"


class Ready(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    database: bool
    index_storage: bool
    worker: bool
    llm_configured: bool


@router.get("/live")
def live() -> Live:
    return Live()


@router.get("/ready")
def ready(settings: Config, response: Response) -> Ready:
    """503 when requests cannot be served. A missing worker only blocks new videos."""
    database = worker = storage = False
    try:
        with session_scope() as session:
            session.execute(text("SELECT 1"))
            database = True
            age = last_heartbeat_age(session)
            worker = age is not None and age.total_seconds() < WORKER_STALE_S
    except Exception:
        pass
    try:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=settings.data_dir):
            storage = True
    except OSError:
        pass
    usable = database and storage
    if not usable:
        response.status_code = 503
    return Ready(
        status="unavailable" if not usable else "ok" if worker else "degraded",
        database=database,
        index_storage=storage,
        worker=worker,
        llm_configured=settings.llm_api_key is not None,
    )
