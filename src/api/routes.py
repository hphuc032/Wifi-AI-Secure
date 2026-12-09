from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from src.api.schemas import CreateDetectionEvent, DetectionEvent
from src.api.services import EventService
from src.database.repository import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MAX_OFFSET,
    EventRepository,
)


router = APIRouter()


@router.get("/")
def root():
    return {
        "name": "Wifi-AI Secure",
        "version": "0.1.0",
        "status": "running",
        "mode": "development",
    }


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "wifi-ai-secure-api",
    }


def get_event_repository(request: Request) -> EventRepository:
    if error_type := getattr(request.app.state, "database_startup_error", None):
        raise error_type("Event storage initialization failed")
    return request.app.state.event_repository


def get_event_service(
    repository: Annotated[EventRepository, Depends(get_event_repository)],
) -> EventService:
    return EventService(repository)


Service = Annotated[EventService, Depends(get_event_service)]


@router.post("/events", status_code=201, responses={409: {"description": "Duplicate event ID"}})
def create_event(event: CreateDetectionEvent, service: Service) -> DetectionEvent:
    return service.create_event(DetectionEvent.model_validate(dict(event)))


@router.get("/events", response_model=list[DetectionEvent])
def list_events(
    service: Service,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
    predicted_label: Annotated[str | None, Query(pattern=r"\S")] = None,
    alert: bool | None = None,
) -> list[DetectionEvent]:
    return service.list_events(limit, offset, predicted_label=predicted_label, alert=alert)


@router.get("/events/{event_id:path}", responses={404: {"description": "Event not found"}})
def get_event(event_id: str, service: Service) -> DetectionEvent:
    return service.get_event(event_id)
