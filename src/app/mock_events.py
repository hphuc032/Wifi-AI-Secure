"""Deterministic synthetic events for the APP-02 demo and API development."""

from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

from src.api.schemas import DetectionEvent, PredictionRecord


_FIXTURE_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
# Each row specifies its alert independently of the mock label and score.
_FIXTURE_ROWS = (
    (0, "MOCK_BASELINE", 0.98, False),
    (0, "MOCK_SIGNAL", 0.82, True),
    (5, "MOCK_SIGNAL", 0.82, False),
    (10, "MOCK_UNCLASSIFIED", None, False),
    (15, "MOCK_SIGNAL", 0.73, True),
    (20, "MOCK_BASELINE", 0.96, False),
)


def load_mock_events() -> list[DetectionEvent]:
    """Return fresh validated events with stable IDs, timestamps and values."""
    events = []
    for row_number, (minutes, label, confidence, alert) in enumerate(_FIXTURE_ROWS, start=1):
        prediction = PredictionRecord(
            predicted_label=label,
            confidence=confidence,
            model_name="mock_detection_fixture",
            model_version="mock-v1",
        )
        fixture_key = f"wifi-ai-secure/app-02/mock-v1/{row_number}"
        events.append(
            DetectionEvent(
                **prediction.model_dump(exclude={"anomaly_score"}),
                event_id=str(uuid5(NAMESPACE_URL, fixture_key)),
                timestamp=_FIXTURE_START + timedelta(minutes=minutes),
                source="synthetic_mock",
                alert=alert,
                details={},
            )
        )
    return events
