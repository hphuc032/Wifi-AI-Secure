from math import inf, nextafter

import pytest
from pydantic import ValidationError

from src.alerts.rules import AlertPolicy, Reason, SignalDecision, evaluate_alert
from src.api.schemas import PredictionRecord


@pytest.fixture
def policy_config():
    return {
        "model_name": "synthetic_model",
        "model_version": "fixture-v1",
        "confidence_calibrated": True,
        "known_labels": ["fixture_normal", "fixture_attack"],
        "label_rules": [
            {"label": "fixture_attack", "severity": "fixture_class", "min_confidence": 0.75},
        ],
        "anomaly_rule": None,
    }


@pytest.fixture
def policy(policy_config):
    return AlertPolicy.model_validate(policy_config)


@pytest.fixture
def anomaly_config():
    return {
        "severity": "fixture_anomaly",
        "direction": "at_or_below",
        "threshold": -2.5,
        "minimum_score": -5.0,
        "maximum_score": 0.0,
    }


def prediction(label="fixture_attack", **fields):
    return PredictionRecord.model_validate({
        "model_name": "synthetic_model",
        "model_version": "fixture-v1",
        "predicted_label": label,
        **fields,
    })


def test_normal_has_no_classifier_rule(policy):
    result = evaluate_alert(prediction("fixture_normal", confidence=1, anomaly_score=-4), policy)
    assert result.classification == SignalDecision(Reason.NO_LABEL_RULE)
    assert result.anomaly == SignalDecision(Reason.ANOMALY_DISABLED)
    assert result.alert is False


@pytest.mark.parametrize(
    ("confidence", "reason", "severity"),
    [
        (None, Reason.CONFIDENCE_MISSING, None),
        (0, Reason.CONFIDENCE_BELOW_THRESHOLD, None),
        (nextafter(0.75, -inf), Reason.CONFIDENCE_BELOW_THRESHOLD, None),
        (0.75, Reason.CONFIDENCE_THRESHOLD_MET, "fixture_class"),
        (nextafter(0.75, inf), Reason.CONFIDENCE_THRESHOLD_MET, "fixture_class"),
    ],
)
def test_attack_with_confidence_rule(policy, confidence, reason, severity):
    result = evaluate_alert(prediction(confidence=confidence), policy)
    assert result.classification == SignalDecision(reason, severity)
    assert result.alert is (severity is not None)


def test_explicit_label_only_rule_allows_missing_confidence(policy_config):
    policy_config["confidence_calibrated"] = False
    policy_config["label_rules"][0]["min_confidence"] = None
    result = evaluate_alert(prediction(), AlertPolicy.model_validate(policy_config))
    assert result.classification == SignalDecision(Reason.LABEL_MATCH, "fixture_class")
    assert result.alert is True


def test_numeric_confidence_does_not_confirm_calibration(policy_config):
    policy_config["confidence_calibrated"] = False
    result = evaluate_alert(prediction(confidence=1), AlertPolicy.model_validate(policy_config))
    assert result.classification == SignalDecision(Reason.CALIBRATION_UNCONFIRMED)
    assert result.alert is False


@pytest.mark.parametrize(
    ("record", "reason"),
    [
        (prediction("FIXTURE_ATTACK", confidence=1, anomaly_score=-4), Reason.UNKNOWN_LABEL),
        (prediction(model_version="fixture-v2", confidence=1, anomaly_score=-4), Reason.MODEL_MISMATCH),
        (prediction(model_name="other_fixture", confidence=1, anomaly_score=-4), Reason.MODEL_MISMATCH),
    ],
)
def test_unsupported_prediction_blocks_both_signals(policy_config, anomaly_config, record, reason):
    policy_config["anomaly_rule"] = anomaly_config
    result = evaluate_alert(record, AlertPolicy.model_validate(policy_config))
    assert result.classification == result.anomaly == SignalDecision(reason)
    assert result.alert is False


@pytest.mark.parametrize(
    ("direction", "score", "reason", "severity"),
    [
        ("at_or_below", None, Reason.ANOMALY_MISSING, None),
        ("at_or_below", -5.01, Reason.ANOMALY_OUT_OF_RANGE, None),
        ("at_or_below", -5, Reason.ANOMALY_THRESHOLD_MET, "fixture_anomaly"),
        ("at_or_below", -2.5, Reason.ANOMALY_THRESHOLD_MET, "fixture_anomaly"),
        ("at_or_below", nextafter(-2.5, inf), Reason.ANOMALY_THRESHOLD_NOT_MET, None),
        ("at_or_above", nextafter(-2.5, -inf), Reason.ANOMALY_THRESHOLD_NOT_MET, None),
        ("at_or_above", -2.5, Reason.ANOMALY_THRESHOLD_MET, "fixture_anomaly"),
        ("at_or_above", 0, Reason.ANOMALY_THRESHOLD_MET, "fixture_anomaly"),
        ("at_or_above", 0.01, Reason.ANOMALY_OUT_OF_RANGE, None),
    ],
)
def test_anomaly_range_and_threshold(policy_config, anomaly_config, direction, score, reason, severity):
    policy_config["anomaly_rule"] = {**anomaly_config, "direction": direction}
    result = evaluate_alert(
        prediction("fixture_normal", confidence=1, anomaly_score=score),
        AlertPolicy.model_validate(policy_config),
    )
    assert result.classification == SignalDecision(Reason.NO_LABEL_RULE)
    assert result.anomaly == SignalDecision(reason, severity)
    assert result.alert is (severity is not None)


def test_anomaly_can_alert_independently_of_missing_confidence(policy_config, anomaly_config):
    policy_config["anomaly_rule"] = {**anomaly_config, "minimum_score": None}
    result = evaluate_alert(prediction(anomaly_score=-10), AlertPolicy.model_validate(policy_config))
    assert result.classification == SignalDecision(Reason.CONFIDENCE_MISSING)
    assert result.anomaly == SignalDecision(Reason.ANOMALY_THRESHOLD_MET, "fixture_anomaly")
    assert result.alert is True


def test_decision_is_deterministic_and_preserves_prediction(policy_config, anomaly_config):
    policy_config["anomaly_rule"] = anomaly_config
    policy = AlertPolicy.model_validate(policy_config)
    record = prediction(confidence=0.9, anomaly_score=-3)
    before = record.model_dump()
    first = evaluate_alert(record, policy)
    policy_config["label_rules"][0]["severity"] = "changed_input_config"
    assert first == evaluate_alert(record, policy)
    assert first.classification == SignalDecision(Reason.CONFIDENCE_THRESHOLD_MET, "fixture_class")
    assert first.anomaly == SignalDecision(Reason.ANOMALY_THRESHOLD_MET, "fixture_anomaly")
    assert first.alert is True
    assert record.model_dump() == before


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"known_labels": []}, "known_labels"),
        ({"known_labels": ["fixture_attack", "fixture_attack"]}, "known_labels"),
        ({"known_labels": ["fixture_normal"]}, "label_rules"),
        ({"confidence_calibrated": "true"}, "confidence_calibrated"),
        ({"default_severity": "fixture"}, "default_severity"),
    ],
)
def test_invalid_policy(policy_config, changes, message):
    with pytest.raises(ValidationError, match=message):
        AlertPolicy.model_validate({**policy_config, **changes})


def test_empty_policy_requires_explicit_configuration():
    with pytest.raises(ValidationError, match="Field required"):
        AlertPolicy.model_validate({})


def test_duplicate_label_rule_is_invalid(policy_config):
    policy_config["label_rules"] *= 2
    with pytest.raises(ValidationError, match="unique labels"):
        AlertPolicy.model_validate(policy_config)


@pytest.mark.parametrize("threshold", [-0.01, 1.01, float("nan"), inf, True, "0.75"])
def test_invalid_confidence_threshold(policy_config, threshold):
    policy_config["label_rules"][0]["min_confidence"] = threshold
    with pytest.raises(ValidationError, match="min_confidence"):
        AlertPolicy.model_validate(policy_config)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"threshold": -6}, "configured score range"),
        ({"minimum_score": 1}, "configured score range"),
        ({"threshold": inf}, "threshold"),
        ({"direction": "higher"}, "direction"),
        ({"severity": " "}, "severity"),
    ],
)
def test_invalid_anomaly_config(policy_config, anomaly_config, changes, message):
    policy_config["anomaly_rule"] = {**anomaly_config, **changes}
    with pytest.raises(ValidationError, match=message):
        AlertPolicy.model_validate(policy_config)
