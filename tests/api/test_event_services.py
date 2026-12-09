import sys
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.api.routes import get_event_service
from src.api.schemas import DetectionEvent
from src.api.services import EventNotFound, EventService
from src.database.repository import (
    DatabaseUnavailable,
    DuplicateEventError,
    EventIntegrityError,
    EventRepository,
    InvalidEventError,
)


@pytest.fixture
def event():
    return DetectionEvent(
        event_id="fixture/1",
        timestamp="2026-01-01T00:00:00Z",
        source="synthetic_fixture",
        predicted_label="MOCK_SIGNAL",
        model_name="fixture",
        model_version="1",
        alert=False,
        details={},
    )


@pytest.fixture
def repository():
    return create_autospec(EventRepository, instance=True, spec_set=True)


@pytest.mark.parametrize(("alert", "confidence"), [(False, 0.99), (True, None)])
def test_create_passes_validated_event_to_storage(monkeypatch, repository, event, alert, confidence):
    monkeypatch.setitem(sys.modules, "src.models", None)
    event = event.model_copy(update={"alert": alert, "confidence": confidence})
    original = event.model_dump()
    saved = event.model_copy()
    repository.insert_event.return_value = saved

    assert EventService(repository).create_event(event) is saved
    repository.insert_event.assert_called_once_with(event)
    assert repository.insert_event.call_args.args[0] is event
    assert event.model_dump() == original


def test_get_existing_event_and_report_missing_id(repository, event):
    repository.get_event.side_effect = [event, None]
    service = EventService(repository)

    assert service.get_event(event.event_id) is event
    repository.get_event.assert_called_once_with(event.event_id)
    with pytest.raises(EventNotFound, match="Event not found"):
        service.get_event("missing")
    assert repository.get_event.call_args.args == ("missing",)


@pytest.mark.parametrize("alert", [False, True, None])
def test_list_forwards_filters_and_page(repository, event, alert):
    page = [event]
    repository.list_events.return_value = page

    result = EventService(repository).list_events(1, 3, predicted_label="MOCK_SIGNAL", alert=alert)
    assert result is page
    repository.list_events.assert_called_once_with(1, 3, predicted_label="MOCK_SIGNAL", alert=alert)


@pytest.mark.parametrize(("method", "error_type"), [
    ("insert_event", DuplicateEventError),
    ("insert_event", InvalidEventError),
    ("get_event", DatabaseUnavailable),
    ("list_events", EventIntegrityError),
    ("list_events", RuntimeError),
])
def test_service_propagates_failures(repository, event, method, error_type):
    failure = error_type("diagnostic detail")
    getattr(repository, method).side_effect = failure
    service = EventService(repository)
    operations = {
        "insert_event": lambda: service.create_event(event),
        "get_event": lambda: service.get_event(event.event_id),
        "list_events": service.list_events,
    }

    with pytest.raises(error_type) as raised:
        operations[method]()
    assert raised.value is failure


def test_http_routes_call_service(tmp_path, event):
    app = create_app(tmp_path / "events.sqlite3")
    service = create_autospec(EventService, instance=True, spec_set=True)
    service.create_event.return_value = event
    service.get_event.side_effect = [event, EventNotFound("internal diagnostic")]
    service.list_events.return_value = [event]
    app.dependency_overrides[get_event_service] = lambda: service
    payload = event.model_dump(mode="json")

    with TestClient(app) as client:
        created = client.post("/events", json=payload)
        assert (created.status_code, created.json()) == (201, payload)
        found = client.get("/events/fixture/1")
        assert (found.status_code, found.json()) == (200, payload)
        service.get_event.assert_called_once_with("fixture/1")
        missing = client.get("/events/missing")
        assert (missing.status_code, missing.json()) == (404, {"detail": "Event not found"})
        page = client.get("/events?limit=1&offset=3&predicted_label=MOCK_SIGNAL&alert=false")
        assert (page.status_code, page.json()) == (200, [payload])

    service.create_event.assert_called_once_with(event)
    assert service.get_event.call_args.args == ("missing",)
    service.list_events.assert_called_once_with(1, 3, predicted_label="MOCK_SIGNAL", alert=False)


@pytest.mark.parametrize(("error_type", "status_code", "detail"), [
    (DuplicateEventError, 409, "Event ID already exists"),
    (InvalidEventError, 422, "Event cannot be stored"),
    (DatabaseUnavailable, 503, "Event storage unavailable"),
    (EventIntegrityError, 500, "Event storage error"),
])
def test_http_sanitizes_storage_failures(tmp_path, caplog, event, error_type, status_code, detail):
    app = create_app(tmp_path / "events.sqlite3")
    service = create_autospec(EventService, instance=True, spec_set=True)
    diagnostic = "SELECT * FROM private/table.sqlite3"
    service.create_event.side_effect = error_type(diagnostic)
    app.dependency_overrides[get_event_service] = lambda: service

    with TestClient(app) as client:
        response = client.post("/events", json=event.model_dump(mode="json"))
        assert (response.status_code, response.json()) == (status_code, {"detail": detail})
    assert diagnostic not in caplog.text
