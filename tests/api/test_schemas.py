import pytest
from pydantic import ValidationError

from src.api.schemas import CreateDetectionEvent, DetectionEvent, PredictionRecord


@pytest.fixture
def prediction():
    return {
        "predicted_label": "Synthetic_Class",
        "model_name": "synthetic_model",
        "model_version": "0.0.1",
    }


@pytest.fixture
def event(prediction):
    return {
        **prediction,
        "event_id": "event-001",
        "timestamp": "2026-01-01T07:00:00+07:00",
        "source": "synthetic_offline",
        "alert": False,
        "details": {"fixture": True},
    }


def test_prediction_preserves_label_and_keeps_anomaly_score_separate(prediction):
    record = PredictionRecord(**prediction, anomaly_score=-2.5)
    assert record.model_dump(exclude_none=True) == {**prediction, "anomaly_score": -2.5}
    assert "alert" not in record.model_dump()


@pytest.mark.parametrize("confidence", [None, 0, 0.91, 1])
def test_prediction_confidence_is_optional_probability(prediction, confidence):
    assert PredictionRecord(**prediction, confidence=confidence).confidence == confidence


@pytest.mark.parametrize("confidence", [-0.01, 1.01, float("nan"), float("inf"), True, "0.91"])
def test_prediction_rejects_invalid_confidence(prediction, confidence):
    with pytest.raises(ValidationError, match="confidence"):
        PredictionRecord(**prediction, confidence=confidence)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("predicted_label", " "),
        ("model_name", ""),
        ("model_version", 1),
        ("anomaly_score", float("inf")),
        ("unexpected", 1),
    ],
)
def test_prediction_rejects_invalid_fields(prediction, field, value):
    with pytest.raises(ValidationError, match=field):
        PredictionRecord.model_validate({**prediction, field: value})


@pytest.mark.parametrize("alert", [False, True])
def test_event_round_trips_the_explicit_alert_and_aware_timestamp(event, alert):
    record = DetectionEvent.model_validate({**event, "confidence": 0.99, "alert": alert})
    assert record.model_dump(mode="json") == {**event, "confidence": 0.99, "alert": alert}
    assert DetectionEvent.model_validate_json(record.model_dump_json()) == record
    assert DetectionEvent.model_validate(event).confidence is None


@pytest.mark.parametrize("field", ["event_id", "timestamp", "source", "alert", "details"])
def test_event_requires_application_fields(event, field):
    del event[field]
    with pytest.raises(ValidationError, match=field):
        DetectionEvent.model_validate(event)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("timestamp", "2026-01-01T00:00:00"),
        ("timestamp", 1767225600),
        ("source", ""),
        ("alert", 1),
        ("details", []),
        ("details", {"values": [float("nan")]}),
        ("anomaly_score", 0.25),
    ],
)
def test_event_rejects_invalid_fields(event, field, value):
    with pytest.raises(ValidationError, match=field):
        DetectionEvent.model_validate({**event, field: value})


@pytest.mark.parametrize(
    "event_id",
    ["", " ", ".", "..", "a/../b", "a//b", "/leading", "trailing/", "a\\b",
     "a?b", "a#b", "a%2Fb", "a b", "a\nb", "a\x00b"],
)
def test_new_event_rejects_unsafe_event_id(event, event_id):
    with pytest.raises(ValidationError, match="event_id"):
        CreateDetectionEvent.model_validate({**event, "event_id": event_id})


@pytest.mark.parametrize(
    "event_id",
    ["normal-id", "550e8400-e29b-41d4-a716-446655440000", "sự-kiện-01", "event/a", "fixture/1"],
)
def test_new_event_accepts_path_safe_event_id(event, event_id):
    assert CreateDetectionEvent.model_validate({**event, "event_id": event_id}).event_id == event_id


@pytest.mark.parametrize("event_id", [".", "..", "a/../b", "a b", "a%2Fb"])
def test_stored_event_preserves_legacy_ids(event, event_id):
    record = DetectionEvent.model_validate({**event, "event_id": event_id})
    assert record.event_id == event_id
    assert DetectionEvent.model_validate_json(record.model_dump_json()) == record


@pytest.mark.parametrize("event_id", ["", " ", None, 1])
def test_stored_event_still_requires_a_nonblank_string_id(event, event_id):
    with pytest.raises(ValidationError, match="event_id"):
        DetectionEvent.model_validate({**event, "event_id": event_id})
