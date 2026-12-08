import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from src.api.schemas import DetectionEvent


SCHEMA = Path(__file__).resolve().parents[2] / "src" / "database" / "schema.sql"
INSERT_EVENT = """
INSERT INTO detection_events (
    event_id, timestamp, source, predicted_label, confidence,
    model_name, model_version, alert, details
) VALUES (
    :event_id, :timestamp, :source, :predicted_label, :confidence,
    :model_name, :model_version, :alert, :details
)
"""


@pytest.fixture
def database():
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.row_factory = sqlite3.Row
        connection.executescript(SCHEMA.read_text(encoding="utf-8"))
        yield connection


@pytest.fixture
def row():
    event = DetectionEvent(
        event_id="event-001",
        timestamp="2026-01-01T00:00:00Z",
        source="synthetic_offline",
        predicted_label="Synthetic_Class",
        model_name="synthetic_model",
        model_version="0.0.1",
        alert=False,
        details={"description": "Dữ liệu mẫu", "counts": [1, 2]},
    )
    values = event.model_dump(mode="json")
    values["details"] = json.dumps(event.details, ensure_ascii=False)
    return values


@pytest.mark.parametrize(("confidence", "alert"), [(None, False), (0.99, False), (None, True)])
def test_event_row_round_trip(database, row, confidence, alert):
    row.update(confidence=confidence, alert=alert)
    database.execute(INSERT_EVENT, row)
    stored = dict(database.execute("SELECT * FROM detection_events").fetchone())
    assert stored == {**row, "alert": int(alert)}
    stored["alert"] = bool(stored["alert"])
    stored["details"] = json.loads(stored["details"])
    assert DetectionEvent.model_validate(stored).model_dump(mode="json") == stored


def test_duplicate_event_id_is_rejected(database, row):
    database.execute(INSERT_EVENT, row)
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(INSERT_EVENT, row)
    assert database.execute("SELECT count(*) FROM detection_events").fetchone()[0] == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("event_id", None),
        ("source", ""),
        ("alert", 2),
        ("alert", None),
        ("confidence", -0.01),
        ("confidence", 1.01),
        ("confidence", "unknown"),
        ("details", "{"),
        ("details", "[]"),
        ("details", None),
    ],
)
def test_invalid_storage_values_are_rejected(database, row, field, value):
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(INSERT_EVENT, {**row, field: value})
    assert database.execute("SELECT count(*) FROM detection_events").fetchone()[0] == 0
