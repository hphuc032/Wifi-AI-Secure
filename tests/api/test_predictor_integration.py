"""Test the preparation boundary with injected synthetic predictors only."""

from dataclasses import replace
from types import MappingProxyType
from unittest.mock import Mock

import pytest

from src.alerts import rules
from src.api.predictor_integration import (
    AnomalyMetadata,
    FeatureBatch,
    FeatureColumn,
    PredictorAdapter,
    PredictorInputError,
    PredictorMetadata,
    PredictorMetadataError,
    PredictorOutputError,
    PredictorUnavailable,
)
from src.api.schemas import DetectionEvent, PredictionRecord
from src.database import repository


@pytest.fixture
def metadata():
    return PredictorMetadata(
        model_name="synthetic",
        model_version="fixture-1",
        feature_schema_version="columns-1",
        preprocessing_version="transform-1",
        features=(
            FeatureColumn(name="bucket", dtype="int"),
            FeatureColumn(name="offset", dtype="float"),
            FeatureColumn(name="rate", dtype="float"),
        ),
        canonical_labels=("FIXTURE_A", "FIXTURE_B"),
        confidence_calibrated=True,
        anomaly=AnomalyMetadata(direction="lower", minimum=-5, maximum=5),
    )


@pytest.fixture
def batch():
    return FeatureBatch("columns-1", "transform-1", ("bucket", "offset", "rate"), [[2, 0.5, 1.5]])


@pytest.fixture
def predictor(metadata):
    fake = Mock(spec=["metadata", "predict"])
    fake.metadata = metadata
    return fake


@pytest.fixture
def record(metadata):
    return {
        "predicted_label": "FIXTURE_A",
        "model_name": metadata.model_name,
        "model_version": metadata.model_version,
    }


def test_injected_predictor_receives_ordered_rows_and_preserves_duplicates(
    metadata, predictor, batch, record, monkeypatch
):
    forbidden = Mock(side_effect=AssertionError("unexpected application side effect"))
    monkeypatch.setattr(repository.sqlite3, "connect", forbidden)
    monkeypatch.setattr(rules, "evaluate_alert", forbidden)
    rows = [[2, 0.5, 1.5], [1, 1.5, 0.5], [2, 0.5, 1.5]]
    predictor.predict.return_value = (
        MappingProxyType(record | {"anomaly_score": -2.0}),
        PredictionRecord(**(record | {"predicted_label": "FIXTURE_B", "confidence": 0.75})),
        dict(record),
    )

    result = PredictorAdapter(predictor, expected=metadata).predict(replace(batch, rows=rows))

    predictor.predict.assert_called_once_with(((2, 0.5, 1.5), (1, 1.5, 0.5), (2, 0.5, 1.5)))
    assert [prediction.predicted_label for prediction in result] == ["FIXTURE_A", "FIXTURE_B", "FIXTURE_A"]
    assert result[0].model_dump(exclude_none=True) == record | {"anomaly_score": -2.0}
    assert result[1].confidence == 0.75
    assert result[2].model_dump(exclude_none=True) == record
    assert result[0] is not result[2]
    forbidden.assert_not_called()


def test_empty_batch_validates_metadata_without_calling_predictor(metadata, predictor, batch):
    adapter = PredictorAdapter(predictor, expected=metadata)
    empty = replace(batch, rows=[])
    assert adapter.predict(empty) == []
    with pytest.raises(PredictorInputError, match="schema version"):
        adapter.predict(replace(empty, schema_version="wrong"))
    predictor.predict.assert_not_called()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"schema_version": "wrong"}, "schema version"),
        ({"preprocessing_version": "wrong"}, "preprocessing version"),
        ({"feature_names": ("offset", "bucket", "rate")}, "feature order"),
        ({"feature_names": ("bucket", "offset")}, "feature names"),
        ({"feature_names": ("bucket", "offset", "offset")}, "feature names"),
        ({"feature_names": ("bucket", "offset", "other")}, "feature names"),
        ({"rows": [[2, 0.5]]}, "row 0"),
        ({"rows": [[True, 0.5, 1.5]]}, "bucket"),
        ({"rows": [[2, 1, 1.5]]}, "offset"),
        ({"rows": [[2, 0.5, float("nan")]]}, "rate"),
    ],
)
def test_invalid_feature_schema_is_rejected_before_inference(metadata, predictor, batch, changes, message):
    with pytest.raises(PredictorInputError, match=message):
        PredictorAdapter(predictor, expected=metadata).predict(replace(batch, **changes))
    predictor.predict.assert_not_called()


@pytest.mark.parametrize("field", ["model_name", "model_version", "preprocessing_version"])
def test_bundle_metadata_mismatch(metadata, predictor, field):
    predictor.metadata = metadata.model_copy(update={field: "wrong"})
    with pytest.raises(PredictorMetadataError, match="mismatch|does not match"):
        PredictorAdapter(predictor, expected=metadata)
    predictor.predict.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"features": ()},
        {"canonical_labels": ("duplicate", "duplicate")},
        {"confidence_calibrated": "true"},
        {"anomaly": {"direction": "lower", "minimum": 5, "maximum": 0}},
    ],
)
def test_invalid_bundle_metadata(metadata, predictor, changes):
    predictor.metadata = metadata.model_copy(update=changes)
    with pytest.raises(PredictorMetadataError, match="invalid predictor metadata"):
        PredictorAdapter(predictor, expected=metadata)
    predictor.predict.assert_not_called()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"model_name": "wrong"}, "model name/version"),
        ({"model_version": "wrong"}, "model name/version"),
        ({"predicted_label": "UNDECLARED"}, "canonical label"),
        ({"confidence": -0.01}, "malformed"),
        ({"confidence": 1.01}, "malformed"),
        ({"confidence": "0.7"}, "malformed"),
        ({"confidence": True}, "malformed"),
        ({"anomaly_score": float("inf")}, "malformed"),
        ({"anomaly_score": 5.01}, "outside declared bounds"),
        ({"anomaly_score": -5.01}, "outside declared bounds"),
        ({"unexpected": True}, "malformed"),
    ],
)
def test_malformed_output(metadata, predictor, batch, record, changes, message):
    predictor.predict.return_value = [record | changes]
    with pytest.raises(PredictorOutputError, match=f"prediction 0.*{message}"):
        PredictorAdapter(predictor, expected=metadata).predict(batch)


def test_prediction_instances_are_revalidated(metadata, predictor, batch, record):
    predictor.predict.return_value = [PredictionRecord.model_construct(**record, confidence=2)]
    with pytest.raises(PredictorOutputError, match="malformed"):
        PredictorAdapter(predictor, expected=metadata).predict(batch)


@pytest.mark.parametrize(
    ("changes", "signal"),
    [({"confidence_calibrated": False}, "confidence"), ({"anomaly": None}, "anomaly_score")],
)
def test_emitted_signals_require_bundle_metadata(metadata, predictor, batch, record, changes, signal):
    expected = metadata.model_copy(update=changes)
    predictor.metadata = expected
    predictor.predict.return_value = [record | {signal: 0.5}]
    with pytest.raises(PredictorOutputError, match="undeclared"):
        PredictorAdapter(predictor, expected=expected).predict(batch)


@pytest.mark.parametrize("count", [0, 2])
def test_output_count_mismatch(metadata, predictor, batch, record, count):
    predictor.predict.return_value = [record] * count
    with pytest.raises(PredictorOutputError, match=f"expected 1 predictions, got {count}"):
        PredictorAdapter(predictor, expected=metadata).predict(batch)


def test_output_must_be_a_sequence(metadata, predictor, batch, record):
    predictor.predict.return_value = record
    with pytest.raises(PredictorOutputError, match="sequence"):
        PredictorAdapter(predictor, expected=metadata).predict(batch)


def test_missing_predictor_fails_without_a_default_implementation(metadata):
    with pytest.raises(PredictorUnavailable):
        PredictorAdapter(None, expected=metadata)


@pytest.mark.parametrize("failure_type", [PredictorUnavailable, RuntimeError, ValueError])
def test_predictor_exceptions_propagate(metadata, predictor, batch, failure_type):
    failure = failure_type("injected failure")
    predictor.predict.side_effect = failure
    with pytest.raises(failure_type) as caught:
        PredictorAdapter(predictor, expected=metadata).predict(batch)
    assert caught.value is failure


def test_prediction_fields_do_not_extend_the_event_schema():
    assert set(DetectionEvent.model_fields) == {
        "predicted_label", "confidence", "model_name", "model_version",
        "event_id", "timestamp", "source", "alert", "details",
    }
    assert DetectionEvent.model_fields["confidence"].default is None
