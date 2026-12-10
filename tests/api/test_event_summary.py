import sqlite3
from contextlib import closing, contextmanager

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.api.schemas import DetectionEvent


ENDPOINT = "/dashboard/event-summary"
EMPTY = {
    "total_events": 0,
    "total_alerts": 0,
    "non_alert_events": 0,
    "alert_rate": None,
    "label_distribution": [],
    "source_distribution": [],
    "timeline": [],
}


@pytest.fixture
def running_app(tmp_path):
    app = create_app(tmp_path / "summary.sqlite3")
    with TestClient(app) as client:
        yield client, app.state.event_repository


def event(event_id, **overrides):
    return DetectionEvent.model_validate({
        "event_id": event_id,
        "timestamp": "2026-01-01T00:00:00+00:00",
        "source": "fixture",
        "predicted_label": "fixture-a",
        "model_name": "fixture-model",
        "model_version": "test",
        "alert": False,
        "details": {},
        **overrides,
    })


def test_empty_database(running_app):
    client, _ = running_app
    response = client.get(ENDPOINT)
    assert response.status_code == 200
    assert response.json() == EMPTY


def test_uses_all_persisted_rows_and_preserves_sources(running_app):
    client, repository = running_app
    for index in range(121):
        experimental = index < 100
        repository.insert_event(event(
            f"fixture/{index}",
            predicted_label="fixture-b" if experimental else "fixture-a",
            source="experimental-fixture" if experimental else "synthetic_mock",
            details={"inference_mode": "experimental"} if experimental else {},
            alert=index % 3 == 0,
        ))

    assert len(client.get("/events", params={"limit": 100}).json()) == 100
    response = client.get(ENDPOINT)
    assert response.status_code == 200
    summary = response.json()
    assert summary["total_events"] == 121
    assert summary["total_alerts"] == 41
    assert summary["non_alert_events"] == 80
    assert summary["alert_rate"] == pytest.approx(41 / 121)
    assert summary["label_distribution"] == [
        {"category": "fixture-b", "count": 100}, {"category": "fixture-a", "count": 21}
    ]
    assert summary["source_distribution"] == [
        {"category": "experimental-fixture", "count": 100}, {"category": "synthetic_mock", "count": 21}
    ]
    assert summary["timeline"] == [
        {"date": "2026-01-01", "total_events": 121, "total_alerts": 41}
    ]


def test_timeline_groups_by_utc_date_at_midnight(running_app):
    client, repository = running_app
    repository.insert_event(event("last", timestamp="2026-01-02T06:59:59.999999+07:00", alert=True))
    repository.insert_event(event("midnight", timestamp="2026-01-02T07:00:00+07:00"))
    repository.insert_event(event("offset", timestamp="2026-01-01T19:00:00-05:00", alert=True))
    assert client.get(ENDPOINT).json()["timeline"] == [
        {"date": "2026-01-01", "total_events": 1, "total_alerts": 1},
        {"date": "2026-01-02", "total_events": 2, "total_alerts": 1},
    ]


def test_source_filter_binds_input_and_filters_all_statistics(running_app):
    client, repository = running_app
    source = "fixture' OR 1=1 --"
    repository.insert_event(event("selected", source=source, alert=True))
    repository.insert_event(event("other", timestamp="2026-01-03T00:00:00+00:00"))
    response = client.get(ENDPOINT, params={"source": source})
    assert response.status_code == 200
    assert response.json() == {
        "total_events": 1,
        "total_alerts": 1,
        "non_alert_events": 0,
        "alert_rate": 1.0,
        "label_distribution": [{"category": "fixture-a", "count": 1}],
        "source_distribution": [{"category": source, "count": 1}],
        "timeline": [{"date": "2026-01-01", "total_events": 1, "total_alerts": 1}],
    }
    assert client.get(ENDPOINT, params={"source": "' OR 1=1 --"}).json() == EMPTY
    assert client.get(ENDPOINT, params={"source": " "}).status_code == 422
    assert client.get(ENDPOINT).json()["total_events"] == 2


def test_summary_event_id_still_round_trips_through_legacy_routes(running_app):
    client, _ = running_app
    created = client.post("/events", json=event("summary").model_dump(mode="json"))
    assert created.status_code == 201
    retrieved = client.get("/events/summary")
    assert retrieved.status_code == 200
    assert retrieved.json() == created.json()
    assert client.get(ENDPOINT).json()["total_events"] == 1


def test_summary_reads_a_consistent_snapshot_during_a_write(running_app, monkeypatch):
    client, repository = running_app
    repository.insert_event(event("before"))
    connect = repository._connect
    commits = []
    with connect() as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"

    @contextmanager
    def interleave_write(**kwargs):
        with connect(**kwargs) as reader:
            def after_totals(statement):
                if "GROUP BY predicted_label" in statement and not commits:
                    with connect() as writer:
                        writer.execute(
                            """
                            INSERT INTO detection_events (
                                event_id, timestamp, source, predicted_label,
                                model_name, model_version, alert, details
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            ("after", "2026-01-02T00:00:00.000000+00:00", "new-source",
                             "fixture-b", "fixture-model", "test", 1, "{}"),
                        )
                    commits.append("after")

            reader.set_trace_callback(after_totals)
            yield reader

    monkeypatch.setattr(repository, "_connect", interleave_write)
    response = client.get(ENDPOINT)
    assert response.status_code == 200
    assert commits == ["after"]
    assert response.json() == {
        "total_events": 1,
        "total_alerts": 0,
        "non_alert_events": 1,
        "alert_rate": 0.0,
        "label_distribution": [{"category": "fixture-a", "count": 1}],
        "source_distribution": [{"category": "fixture", "count": 1}],
        "timeline": [{"date": "2026-01-01", "total_events": 1, "total_alerts": 0}],
    }
    assert client.get(ENDPOINT).json()["total_events"] == 2


def test_invalid_stored_day_returns_sanitized_error(running_app):
    client, repository = running_app
    repository.insert_event(event("fixture"))
    with closing(sqlite3.connect(repository.path)) as db, db:
        db.execute("UPDATE detection_events SET timestamp = ?", ("invalid stored date",))
    response = client.get(ENDPOINT)
    assert response.status_code == 500
    assert response.json() == {"detail": "Event storage error"}
