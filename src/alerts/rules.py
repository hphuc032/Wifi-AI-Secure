"""Evaluate predictions against explicit, model-scoped alert policies."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictBool, model_validator

from src.api.schemas import AnomalyScore, NonBlankString, PredictionRecord, Probability


class _PolicyModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")


class LabelRule(_PolicyModel):
    label: NonBlankString
    severity: NonBlankString
    min_confidence: Probability | None


class AnomalyRule(_PolicyModel):
    severity: NonBlankString
    direction: Literal["at_or_above", "at_or_below"]
    threshold: AnomalyScore
    minimum_score: AnomalyScore | None
    maximum_score: AnomalyScore | None

    def contains(self, score: float) -> bool:
        return (self.minimum_score is None or score >= self.minimum_score) and (
            self.maximum_score is None or score <= self.maximum_score
        )

    @model_validator(mode="after")
    def validate_score_range(self) -> "AnomalyRule":
        if not self.contains(self.threshold):
            raise ValueError("anomaly threshold must be within the configured score range")
        return self


class AlertPolicy(_PolicyModel):
    model_name: NonBlankString
    model_version: NonBlankString
    # Set true only from trusted metadata confirming calibration for this model version.
    confidence_calibrated: StrictBool
    known_labels: tuple[NonBlankString, ...]
    label_rules: tuple[LabelRule, ...]
    anomaly_rule: AnomalyRule | None

    @model_validator(mode="after")
    def validate_labels(self) -> "AlertPolicy":
        known = set(self.known_labels)
        if not known or len(known) != len(self.known_labels):
            raise ValueError("known_labels must be nonempty and unique")
        rules = {rule.label for rule in self.label_rules}
        if len(rules) != len(self.label_rules) or not rules <= known:
            raise ValueError("label_rules must use unique labels from known_labels")
        return self


class Reason(StrEnum):
    MODEL_MISMATCH = "model_mismatch"
    UNKNOWN_LABEL = "unknown_label"
    NO_LABEL_RULE = "no_label_rule"
    LABEL_MATCH = "label_match"
    CONFIDENCE_MISSING = "confidence_missing"
    CALIBRATION_UNCONFIRMED = "calibration_unconfirmed"
    CONFIDENCE_BELOW_THRESHOLD = "confidence_below_threshold"
    CONFIDENCE_THRESHOLD_MET = "confidence_threshold_met"
    ANOMALY_DISABLED = "anomaly_disabled"
    ANOMALY_MISSING = "anomaly_missing"
    ANOMALY_OUT_OF_RANGE = "anomaly_out_of_range"
    ANOMALY_THRESHOLD_NOT_MET = "anomaly_threshold_not_met"
    ANOMALY_THRESHOLD_MET = "anomaly_threshold_met"


@dataclass(frozen=True)
class SignalDecision:
    reason: Reason
    severity: str | None = None

    @property
    def alert(self) -> bool:
        return self.severity is not None


@dataclass(frozen=True)
class AlertDecision:
    classification: SignalDecision
    anomaly: SignalDecision

    @property
    def alert(self) -> bool:
        return self.classification.alert or self.anomaly.alert


def _evaluate_label(prediction: PredictionRecord, policy: AlertPolicy) -> SignalDecision:
    rule = next((rule for rule in policy.label_rules if rule.label == prediction.predicted_label), None)
    if rule is None:
        return SignalDecision(Reason.NO_LABEL_RULE)
    if rule.min_confidence is None:
        return SignalDecision(Reason.LABEL_MATCH, rule.severity)
    if prediction.confidence is None:
        return SignalDecision(Reason.CONFIDENCE_MISSING)
    if not policy.confidence_calibrated:
        return SignalDecision(Reason.CALIBRATION_UNCONFIRMED)
    if prediction.confidence >= rule.min_confidence:
        return SignalDecision(Reason.CONFIDENCE_THRESHOLD_MET, rule.severity)
    return SignalDecision(Reason.CONFIDENCE_BELOW_THRESHOLD)


def _evaluate_anomaly(score: float | None, rule: AnomalyRule | None) -> SignalDecision:
    if rule is None:
        return SignalDecision(Reason.ANOMALY_DISABLED)
    if score is None:
        return SignalDecision(Reason.ANOMALY_MISSING)
    if not rule.contains(score):
        return SignalDecision(Reason.ANOMALY_OUT_OF_RANGE)
    matches = score >= rule.threshold if rule.direction == "at_or_above" else score <= rule.threshold
    if matches:
        return SignalDecision(Reason.ANOMALY_THRESHOLD_MET, rule.severity)
    return SignalDecision(Reason.ANOMALY_THRESHOLD_NOT_MET)


def evaluate_alert(prediction: PredictionRecord, policy: AlertPolicy) -> AlertDecision:
    """Evaluate a validated prediction with a required, validated policy."""
    if (prediction.model_name, prediction.model_version) != (policy.model_name, policy.model_version):
        blocked = SignalDecision(Reason.MODEL_MISMATCH)
        return AlertDecision(blocked, blocked)
    if prediction.predicted_label not in policy.known_labels:
        blocked = SignalDecision(Reason.UNKNOWN_LABEL)
        return AlertDecision(blocked, blocked)

    return AlertDecision(
        classification=_evaluate_label(prediction, policy),
        anomaly=_evaluate_anomaly(prediction.anomaly_score, policy.anomaly_rule),
    )
