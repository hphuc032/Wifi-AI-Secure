import sqlite3
import sys
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timezone

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.api.routes import get_event_repository
from src.api.schemas import DetectionEvent
from src.database.repository import (
    DuplicateEventError,
    EventIntegrityError,
    EventRepository,
    InvalidEventError,
)


@pytest.fixture
def payload():
    return {
        "event_id": "event/a",
        "timestamp": "2026-01-01T07:00:00+07:00",
        "source": "synthetic_offline",
        "predicted_label": "Synthetic_Class",
        "model_name": "fixture",
        "model_version": "0.1",
        "alert": False,
        "details": {"message": "Dữ liệu mẫu", "nested": [1, {"ok": True}, None]},
    }


@pytest.fixture
def repository(tmp_path):
    repo = EventRepository(tmp_path / "events.sqlite3")
    repo.initialize_database()
    return repo


@pytest.mark.parametrize("confidence", [None, 0.91])
def test_initialize_and_round_trip(repository, payload, confidence):
    assert repository.list_events() == []
    assert repository.get_event("missing") is None
    event = DetectionEvent(**payload, confidence=confidence)
    saved = repository.insert_event(event)
    assert saved == event
    assert saved.timestamp.tzinfo is timezone.utc
    repository.initialize_database()
    assert repository.get_event(event.event_id) == saved
    with closing(sqlite3.connect(repository.path)) as db:
        assert db.execute(
            "SELECT confidence, alert FROM detection_events"
        ).fetchone() == (confidence, 0)


def test_duplicate_preserves_original(repository, payload):
    original = repository.insert_event(DetectionEvent(**payload))
    with pytest.raises(DuplicateEventError):
        repository.insert_event(DetectionEvent(**{**payload, "alert": True}))
    assert repository.list_events() == [original]


def test_concurrent_duplicate_has_one_winner(repository, payload):
    event = DetectionEvent(**payload)

    def insert() -> str:
        try:
            repository.insert_event(event)
        except DuplicateEventError:
            return "duplicate"
        return "created"

    with ThreadPoolExecutor(max_workers=2) as executor:
        attempts = [executor.submit(insert) for _ in range(2)]
        assert sorted(attempt.result() for attempt in attempts) == ["created", "duplicate"]
    assert repository.list_events() == [event]


def test_real_transaction_rolls_back_trigger_side_effect(repository, payload):
    with closing(sqlite3.connect(repository.path)) as db:
        db.executescript("""
            CREATE TABLE audit (event_id TEXT);
            CREATE TRIGGER fail_event AFTER INSERT ON detection_events BEGIN
                INSERT INTO audit VALUES (NEW.event_id);
                SELECT RAISE(FAIL, 'internal trigger detail');
            END;
        """)
    with pytest.raises(EventIntegrityError):
        repository.insert_event(DetectionEvent(**payload))
    assert repository.list_events() == []
    with closing(sqlite3.connect(repository.path)) as db:
        assert db.execute("SELECT * FROM audit").fetchall() == []


def test_legacy_and_new_timestamps_order_in_sqlite(repository, payload):
    for event_id, timestamp in (
        ("a", payload["timestamp"]),
        ("b", "2026-01-01T00:00:00Z"),
        ("c", "2025-12-31T19:00:00.000001-05:00"),
    ):
        repository.insert_event(DetectionEvent(**(payload | {
            "event_id": event_id, "timestamp": timestamp,
        })))
    with closing(sqlite3.connect(repository.path)) as db, db:
        db.execute("UPDATE detection_events SET timestamp = ? WHERE event_id = 'a'",
                   (payload["timestamp"],))
    repository.initialize_database()
    with closing(sqlite3.connect(repository.path)) as db:
        assert db.execute("SELECT timestamp FROM detection_events ORDER BY event_id").fetchall() == [
            ("2026-01-01T00:00:00.000000+00:00",),
            ("2026-01-01T00:00:00.000000+00:00",),
            ("2026-01-01T00:00:00.000001+00:00",),
        ]
    assert [event.event_id for event in repository.list_events()] == ["c", "b", "a"]
    assert [event.event_id for event in repository.list_events(1, 1)] == ["b"]
    with pytest.raises(ValueError):
        repository.list_events(101)


@pytest.mark.parametrize("changes", [
    {"timestamp": "2026-01-01T00:00:00"},
    {"timestamp": "0001-01-01T00:00:00+01:00"},
    {"details": {"bad": float("nan")}},
    {"details": []},
    {"confidence": 1.01},
])
def test_repository_rejects_invalid_data(repository, payload, changes):
    event = DetectionEvent(**payload).model_copy(update=changes)
    with pytest.raises(InvalidEventError):
        repository.insert_event(event)
    assert repository.list_events() == []


def test_http_round_trip_and_isolation(tmp_path, payload, monkeypatch):
    monkeypatch.setitem(sys.modules, "src.models", None)
    monkeypatch.setitem(sys.modules, "src.alerts", None)
    first = tmp_path / "first.sqlite3"
    app = create_app(first)
    assert not first.exists()
    with TestClient(app) as client:
        assert client.get("/events").json() == []
        created = client.post("/events", json=payload)
        assert created.status_code == 201
        expected = payload | {"confidence": None, "timestamp": "2026-01-01T00:00:00Z"}
        assert created.json() == expected
        assert client.post("/events", json=payload).status_code == 409
        response = client.get("/events/event/a")
        assert response.status_code == 200
        assert response.json() == expected
        assert client.get("/events/missing").status_code == 404
        newer = payload | {"event_id": "newer", "timestamp": "2026-01-01T01:00:00Z"}
        assert client.post("/events", json=newer).status_code == 201
        assert [event["event_id"] for event in client.get("/events").json()] == [
            "newer", "event/a",
        ]
        assert client.get("/events?limit=1&offset=1").json() == [expected]
        assert client.get("/").json()["status"] == "running"
        assert client.get("/health").json()["status"] == "ok"
        schema = client.get("/openapi.json").json()
        assert schema["paths"]["/events"]["post"]["responses"]["201"]["content"][
            "application/json"
        ]["schema"]["$ref"] == "#/components/schemas/DetectionEvent"
        assert "/events/{event_id}" in schema["paths"]
    with TestClient(create_app(tmp_path / "second.sqlite3")) as other:
        assert other.get("/events").json() == []
    with TestClient(create_app(first)) as restarted:
        assert restarted.get("/events/event/a").json() == expected


@pytest.mark.parametrize(
    "event_id", [".", "..", "a/../b", "a//b", "a\\b", "a?b", "a#b", "a%2Fb", "a b", "a\x00b"]
)
def test_http_rejects_unsafe_event_ids_without_persisting(tmp_path, payload, event_id):
    database = tmp_path / "events.sqlite3"
    with TestClient(create_app(database)) as client:
        response = client.post("/events", json=payload | {"event_id": event_id})
        assert response.status_code == 422
        assert client.get("/events").json() == []
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT COUNT(*) FROM detection_events").fetchone() == (0,)


def test_http_normal_uuid_and_unicode_event_ids_round_trip(tmp_path, payload):
    with TestClient(create_app(tmp_path / "events.sqlite3")) as client:
        for event_id in ("normal-id", "550e8400-e29b-41d4-a716-446655440000", "sự-kiện-01"):
            created = client.post("/events", json=payload | {"event_id": event_id})
            assert created.status_code == 201
            found = client.get(f"/events/{quote(event_id, safe='')}")
            assert found.status_code == 200
            assert found.json()["event_id"] == event_id
        assert len(client.get("/events").json()) == 3


@pytest.mark.parametrize(
    "query", ["limit=0", "limit=101", "limit=x", "offset=-1", "offset=9223372036854775808"]
)
def test_page_validation(tmp_path, query):
    with TestClient(create_app(tmp_path / "db.sqlite3")) as client:
        assert client.get(f"/events?{query}").status_code == 422


def test_invalid_body(tmp_path, payload):
    with TestClient(create_app(tmp_path / "db.sqlite3")) as client:
        assert client.post("/events", json=payload | {"alert": 1}).status_code == 422
        response = client.post("/events", content='{"details":{"value":NaN}}')
        assert response.status_code == 422
        assert client.get("/events").json() == []


def test_database_unavailable_at_startup(tmp_path):
    blocked = tmp_path / "private-directory"
    blocked.write_text("file", encoding="utf-8")
    with TestClient(create_app(blocked / "db.sqlite3")) as client:
        response = client.get("/events")
        assert response.status_code == 503
        assert response.json() == {"detail": "Event storage unavailable"}
        assert client.get("/health").status_code == 200


def test_database_failure_and_dependency_override(tmp_path, repository, payload):
    app = create_app(tmp_path / "default.sqlite3")
    app.dependency_overrides[get_event_repository] = lambda: repository
    with closing(sqlite3.connect(repository.path)) as db:
        db.executescript("""
            CREATE TRIGGER fail_event AFTER INSERT ON detection_events BEGIN
                SELECT RAISE(FAIL, 'private SQL detail');
            END;
        """)
    with TestClient(app) as client:
        response = client.post("/events", json=payload)
        assert response.status_code == 500
        assert response.json() == {"detail": "Event storage error"}
        repository.path.unlink()
        response = client.get("/events")
        assert response.status_code == 503
        assert response.json() == {"detail": "Event storage unavailable"}
