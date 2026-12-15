"""Application operations for validated detection events."""

from src.api.event_summary import EventSummary
from src.api.schemas import DetectionEvent
from src.database.repository import DEFAULT_LIMIT, EventRepository


class EventNotFound(Exception):
    """No persisted event has the requested ID."""


class EventService:
    """Orchestrate event operations and propagate typed repository failures."""

    def __init__(self, repository: EventRepository) -> None:
        self._repository = repository

    def create_event(self, event: DetectionEvent) -> DetectionEvent:
        return self._repository.insert_event(event)

    def get_event(self, event_id: str) -> DetectionEvent:
        event = self._repository.get_event(event_id)
        if event is None:
            raise EventNotFound("Event not found")
        return event

    def list_events(
        self,
        limit: int = DEFAULT_LIMIT,
        offset: int = 0,
        *,
        predicted_label: str | None = None,
        alert: bool | None = None,
    ) -> list[DetectionEvent]:
        return self._repository.list_events(
            limit, offset, predicted_label=predicted_label, alert=alert
        )

    def summarize_events(self, *, source: str | None = None) -> EventSummary:
        return self._repository.summarize_events(source=source)
