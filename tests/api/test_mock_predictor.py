from datetime import datetime, timezone

import pytest

from src.alerts.rules import AlertPolicy, LabelRule, Reason, evaluate_alert
from src.api.predictor import MockFeatureBatch, MockPredictor
from src.api.schemas import DetectionEvent, PredictionRecord
from src.api.services import EventService
from src.database.repository import EventRepository


FEATURE_NAMES = ("fixture_left", "fixture_right")
SCHEMA_VERSION = "mock-features-v1"


def test_predict_preserves_count_order_and_prediction_contract():
    rows = [(3, 1), (0, 2), (3, 1), (-2.5, -2.5)]
    predictions = MockPredictor().predict(MockFeatureBatch(SCHEMA_VERSION, FEATURE_NAMES, rows))

    assert len(predictions) == len(rows)
    assert all(isinstance(record, PredictionRecord) for record in predictions)
    assert [record.model_dump(exclude_none=True) for record in predictions] == [
        {
            "predicted_label": label,
            "model_name": "app_mock_predictor",
            "model_version": "1.0.0",
        }
        for label in ("MOCK_SIGNAL", "MOCK_BASELINE", "MOCK_SIGNAL", "MOCK_BASELINE")
    ]
    assert all(record.confidence is None and record.anomaly_score is None for record in predictions)


def test_predict_is_repeatable_and_returns_independent_records():
    rows = [[1, 0], [1, 0]]
    batch = MockFeatureBatch(SCHEMA_VERSION, list(FEATURE_NAMES), rows)
    predictor = MockPredictor()
    first = predictor.predict(batch)
    second = predictor.predict(batch)

    assert first == second == MockPredictor().predict(batch)
    assert first[0] is not first[1]
    assert first[0] is not second[0]
    assert rows == [[1, 0], [1, 0]]
    assert batch.feature_names == list(FEATURE_NAMES)


def test_predict_returns_no_records_for_valid_empty_batch():
    assert MockPredictor().predict(MockFeatureBatch(SCHEMA_VERSION, FEATURE_NAMES, ())) == []


@pytest.mark.parametrize(
    ("version", "names", "message"),
    [
        ("mock-features-v2", FEATURE_NAMES, "schema version"),
        (SCHEMA_VERSION, ("fixture_left",), r"missing=\['fixture_right'\]"),
        (SCHEMA_VERSION, (*FEATURE_NAMES, "fixture_extra"), r"unexpected=\['fixture_extra'\]"),
        (SCHEMA_VERSION, ("fixture_left", "fixture_left"), "duplicate feature"),
        (SCHEMA_VERSION, FEATURE_NAMES[::-1], "feature order"),
        (SCHEMA_VERSION, "fixture_left", "list or tuple of strings"),
        (SCHEMA_VERSION, ("fixture_left", 1), "list or tuple of strings"),
    ],
)
def test_predict_rejects_invalid_metadata_even_with_no_rows(version, names, message):
    with pytest.raises(ValueError, match=message):
        MockPredictor().predict(MockFeatureBatch(version, names, ()))


@pytest.mark.parametrize("rows", [None, "rows", {"fixture_left": 1}])
def test_predict_rejects_invalid_row_container(rows):
    with pytest.raises(ValueError, match="rows must be a list or tuple"):
        MockPredictor().predict(MockFeatureBatch(SCHEMA_VERSION, FEATURE_NAMES, rows))


@pytest.mark.parametrize("row", [(), (1,), (1, 2, 3), "12", None])
def test_predict_rejects_malformed_rows(row):
    with pytest.raises(ValueError, match="row 1 must contain exactly 2 values"):
        MockPredictor().predict(MockFeatureBatch(SCHEMA_VERSION, FEATURE_NAMES, [(1, 0), row]))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), True, "1", None])
def test_predict_rejects_nonfinite_or_nonnumeric_values(value):
    with pytest.raises(ValueError, match="row 0 feature fixture_right must be a finite"):
        MockPredictor().predict(MockFeatureBatch(SCHEMA_VERSION, FEATURE_NAMES, [(0, value)]))


def test_predict_rejects_rows_without_schema_metadata():
    with pytest.raises(ValueError, match="MockFeatureBatch"):
        MockPredictor().predict([(1, 0)])


def test_synthetic_prediction_alert_and_event_storage(tmp_path):
    repository = EventRepository(tmp_path / "mock-events.sqlite3")
    repository.initialize_database()
    service = EventService(repository)
    policy = AlertPolicy(
        model_name="app_mock_predictor",
        model_version="1.0.0",
        confidence_calibrated=False,
        known_labels=("MOCK_BASELINE", "MOCK_SIGNAL"),
        label_rules=(LabelRule(label="MOCK_SIGNAL", severity="fixture_only", min_confidence=None),),
        anomaly_rule=None,
    )
    batch = MockFeatureBatch(SCHEMA_VERSION, FEATURE_NAMES, [(0, 2), (3, 1)])
    predictions = MockPredictor().predict(batch)

    assert service.list_events() == []
    for index, (prediction, expected_alert) in enumerate(zip(predictions, (False, True), strict=True)):
        decision = evaluate_alert(prediction, policy)
        assert decision.alert is expected_alert
        assert decision.classification.reason == (Reason.LABEL_MATCH if expected_alert else Reason.NO_LABEL_RULE)
        assert decision.anomaly.reason == Reason.ANOMALY_DISABLED
        event = DetectionEvent(
            **prediction.model_dump(exclude={"anomaly_score"}, exclude_none=True),
            event_id=f"fixture-{index}",
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="synthetic_fixture",
            alert=decision.alert,
            details={"fixture_row": index},
        )
        assert service.create_event(event) == service.get_event(event.event_id) == event
    assert [event.event_id for event in service.list_events(alert=True)] == ["fixture-1"]
    assert [event.event_id for event in service.list_events(alert=False)] == ["fixture-0"]
