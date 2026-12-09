from datetime import timedelta
from uuid import UUID

import pytest
from pydantic import ValidationError

from src.api.schemas import DetectionEvent, PredictionRecord
from src.app.mock_events import load_mock_events


def test_mock_events_are_deterministic_and_independent():
    events = load_mock_events()
    snapshot = [event.model_dump_json() for event in events]

    assert len({event.event_id for event in events}) == len(events)
    events[0].details["changed"] = True
    events.clear()
    assert [event.model_dump_json() for event in load_mock_events()] == snapshot


def test_mock_events_follow_prediction_and_event_contracts():
    events = load_mock_events()
    for event in events:
        assert DetectionEvent.model_validate_json(event.model_dump_json()) == event
        assert UUID(event.event_id).version == 5
        assert event.timestamp.utcoffset() == timedelta(0)
        assert event.source == "synthetic_mock"
        assert event.predicted_label.startswith("MOCK_")
        prediction = PredictionRecord.model_validate(
            event.model_dump(include={"predicted_label", "confidence", "model_name", "model_version"})
        )
        assert prediction.model_name.startswith("mock_")
        assert prediction.model_version.startswith("mock-")
        assert prediction.anomaly_score is None

    assert any(event.confidence is None for event in events)
    comparable_events = [
        event for event in events if event.predicted_label == "MOCK_SIGNAL" and event.confidence == 0.82
    ]
    assert {event.alert for event in comparable_events} == {True, False}


def test_mock_payload_requires_explicit_alert():
    payload = load_mock_events()[0].model_dump(exclude={"alert", "confidence"})
    with pytest.raises(ValidationError) as error:
        DetectionEvent.model_validate(payload)
    assert error.value.errors()[0]["loc"] == ("alert",)
    assert DetectionEvent.model_validate({**payload, "alert": False}).confidence is None
