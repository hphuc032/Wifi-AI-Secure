
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Protocol

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from src.api.inference import ExperimentalInference
from src.api.replay_runtime import ReplayExecution
from src.api.routes import experimental_router, router
from src.api.replay_routes import replay_router
from src.api.services import EventNotFound
from src.database.repository import (
    DatabaseError,
    DatabaseUnavailable,
    DuplicateEventError,
    EventRepository,
    InvalidEventError,
)
from src.database.replay_repository import ReplayRepository

logger = logging.getLogger(__name__)


class ReplayLoader(Protocol):
    def load(self) -> ReplayExecution: ...


async def database_error_response(request: Request, error: DatabaseError) -> JSONResponse:
    if isinstance(error, DuplicateEventError):
        return JSONResponse({"detail": "Event ID already exists"}, status_code=409)
    logger.error("Event storage operation failed (%s)", type(error).__name__)
    if isinstance(error, DatabaseUnavailable):
        return JSONResponse({"detail": "Event storage unavailable"}, status_code=503)
    return JSONResponse({"detail": "Event storage error"}, status_code=500)


async def invalid_event_response(request: Request, error: InvalidEventError) -> JSONResponse:
    return JSONResponse({"detail": "Event cannot be stored"}, status_code=422)


async def event_not_found_response(request: Request, error: EventNotFound) -> JSONResponse:
    return JSONResponse({"detail": "Event not found"}, status_code=404)


async def validation_error_response(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    if request.url.path.rstrip("/") == "/experimental/inference":
        return JSONResponse({"detail": "Invalid inference request"}, status_code=422)
    # Avoid echoing arbitrary payloads, including non-finite JSON values.
    detail = [
        {"loc": item["loc"], "msg": item["msg"], "type": item["type"]}
        for item in error.errors()
    ]
    return JSONResponse({"detail": detail}, status_code=422)


def create_app(
    database_path: Path | None = None,
    *,
    experimental_inference: ExperimentalInference | None = None,
    experimental_inference_token: str | None = None,
    experimental_replay_runtime: ReplayLoader | None = None,
) -> FastAPI:
    requires_experimental_token = (
        experimental_inference is not None or experimental_replay_runtime is not None
    )
    if requires_experimental_token and (
        not experimental_inference_token
        or len(experimental_inference_token) < 32
        or not experimental_inference_token.isascii()
        or not all(char.isalnum() or char in "-_" for char in experimental_inference_token)
    ):
        raise ValueError("Experimental APIs require a URL-safe bearer token of at least 32 characters")
    if database_path is None:
        configured_path = os.environ.get("WIFI_AI_SQLITE_PATH")
        database_path = (
            Path(configured_path).expanduser() if configured_path else
            Path.home() / ".wifi-ai-secure" / "events.sqlite3"
        )
    repository = EventRepository(database_path)
    replay_repository = ReplayRepository(database_path)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.database_startup_error = None
        try:
            await run_in_threadpool(repository.initialize_database)
        except DatabaseError as error:
            logger.error("Event storage initialization failed (%s)", type(error).__name__)
            application.state.database_startup_error = type(error)
        if experimental_replay_runtime is not None:
            application.state.replay_execution = None
            try:
                application.state.replay_execution = await run_in_threadpool(
                    experimental_replay_runtime.load
                )
            except Exception:
                logger.error("Experimental replay runtime unavailable")
        try:
            yield
        finally:
            application.state.replay_execution = None

    application = FastAPI(
        title="Wifi-AI Secure API",
        description="AI-assisted Wi-Fi attack detection system",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.event_repository = repository
    if getattr(experimental_replay_runtime, "loopback_only", False):
        @application.middleware("http")
        async def restrict_m2(request: Request, call_next):
            if not request.client or request.client.host not in ("127.0.0.1", "::1"):
                return JSONResponse({"detail": "Local demo only"}, status_code=403)
            return await call_next(request)
    application.state.replay_repository = replay_repository
    application.state.experimental_inference = experimental_inference
    application.state.replay_execution = None
    application.state.experimental_inference_token = (
        experimental_inference_token.encode("ascii") if requires_experimental_token else None
    )
    application.add_exception_handler(DatabaseError, database_error_response)
    application.add_exception_handler(InvalidEventError, invalid_event_response)
    application.add_exception_handler(EventNotFound, event_not_found_response)
    application.add_exception_handler(RequestValidationError, validation_error_response)
    application.include_router(router)
    application.include_router(experimental_router)
    application.include_router(replay_router)
    return application


app = create_app()
