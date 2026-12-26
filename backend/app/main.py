import logging
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from app.api import chat, evaluation, health, preferences, study, videos
from app.config import get_settings
from app.errors import AppError
from app.logging import configure_logging, request_id
from app.services.search import warm_models

log = logging.getLogger(__name__)


def error_response(status: int, code: str, message: str, details: object = None) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "details": details or {}}}, status
    )


def _warm_models() -> None:
    try:
        warm_models()
        log.info("models ready")
    except Exception:
        log.exception("models could not be loaded; they will be tried again on first use")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if get_settings().warm_models:
        threading.Thread(target=_warm_models, daemon=True).start()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="YouTube Intelligence",
        version="0.1.0",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
        lifespan=lifespan,
        # Readable names for the generated TypeScript client.
        generate_unique_id_function=lambda route: route.name,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        token = request_id.set(uuid.uuid4().hex[:12])
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={"fields": {"path": request.url.path}})
            response = error_response(500, "internal_error", "Something went wrong on the server.")
        response.headers["X-Request-ID"] = request_id.get() or ""
        log.info(
            "request",
            extra={
                "fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": round((time.perf_counter() - started) * 1000, 1),
                }
            },
        )
        request_id.reset(token)
        return response

    @app.exception_handler(AppError)
    async def on_app_error(_: Request, exc: AppError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(HTTPException)
    async def on_http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return error_response(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            {"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]}
            for e in exc.errors()
        ]
        first = fields[0]
        message = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
        return error_response(
            422, "validation_error", message, {"fields": jsonable_encoder(fields)}
        )

    @app.exception_handler(OperationalError)
    async def on_database_error(_: Request, exc: OperationalError) -> JSONResponse:
        log.error("database unavailable", exc_info=exc)
        return error_response(503, "database_unavailable", "The database is not available.")

    api = APIRouter(prefix="/api/v1")
    for module in (health, videos, chat, study, evaluation, preferences):
        api.include_router(module.router)
    app.include_router(api)
    return app


app = create_app()
