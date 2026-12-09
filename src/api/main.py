
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from src.api.routes import router
from src.api.services import EventNotFound
from src.database.repository import (
    DatabaseError,
    DatabaseUnavailable,
    DuplicateEventError,
    EventRepository,
    InvalidEventError,
)

logger = logging.getLogger(__name__)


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
    # Avoid echoing arbitrary payloads, including non-finite JSON values.
    detail = [
        {"loc": item["loc"], "msg": item["msg"], "type": item["type"]}
        for item in error.errors()
    ]
    return JSONResponse({"detail": detail}, status_code=422)


def create_app(database_path: Path | None = None) -> FastAPI:
    if database_path is None:
        configured_path = os.environ.get("WIFI_AI_SQLITE_PATH")
        database_path = (
            Path(configured_path).expanduser() if configured_path else
            Path.home() / ".wifi-ai-secure" / "events.sqlite3"
        )
    repository = EventRepository(database_path)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.database_startup_error = None
        try:
            await run_in_threadpool(repository.initialize_database)
        except DatabaseError as error:
            logger.error("Event storage initialization failed (%s)", type(error).__name__)
            application.state.database_startup_error = type(error)
        yield

    application = FastAPI(
        title="Wifi-AI Secure API",
        description="AI-assisted Wi-Fi attack detection system",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.event_repository = repository
    application.add_exception_handler(DatabaseError, database_error_response)
    application.add_exception_handler(InvalidEventError, invalid_event_response)
    application.add_exception_handler(EventNotFound, event_not_found_response)
    application.add_exception_handler(RequestValidationError, validation_error_response)
    application.include_router(router)
    return application


app = create_app()
