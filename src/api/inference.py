"""Orchestrate explicitly configured experimental predictions and event writes."""

from datetime import datetime, timezone
from uuid import uuid4

from src.alerts.rules import AlertPolicy, evaluate_alert
from src.api.predictor_integration import (
    FeatureBatch,
    Predictor,
    PredictorAdapter,
    PredictorInputError,
    PredictorMetadata,
    PredictorMetadataError,
)
from src.api.schemas import CreateDetectionEvent, DetectionEvent
from src.api.services import EventService
from src.database.repository import DatabaseError, DatabaseUnavailable, InvalidEventError


class InferenceFailed(RuntimeError):
    """Prediction or alert preparation failed before any event was written."""


class InferenceWriteFailed(RuntimeError):
    def __init__(self, status_code: int, persisted_event_ids: tuple[str, ...]) -> None:
        super().__init__("Inference event write failed")
        self.status_code = status_code
        self.persisted_event_ids = persisted_event_ids


class ExperimentalInference:
    def __init__(
        self, predictor: Predictor, *, expected: PredictorMetadata, policy: AlertPolicy
    ) -> None:
        self._adapter = PredictorAdapter(predictor, expected=expected)
        expected = PredictorMetadata.model_validate(expected)
        policy = AlertPolicy.model_validate(policy)
        if (
            (policy.model_name, policy.model_version) != (expected.model_name, expected.model_version)
            or set(policy.known_labels) != set(expected.canonical_labels)
            or policy.confidence_calibrated != expected.confidence_calibrated
        ):
            raise PredictorMetadataError("alert policy does not match predictor metadata")
        if policy.anomaly_rule is not None:
            anomaly = expected.anomaly
            direction = "at_or_above" if anomaly and anomaly.direction == "higher" else "at_or_below"
            if anomaly is None or policy.anomaly_rule.direction != direction:
                raise PredictorMetadataError("anomaly policy does not match predictor metadata")
        self._policy = policy

    def run(
        self, batch: FeatureBatch, *, source: str, events: EventService
    ) -> list[DetectionEvent]:
        try:
            predictions = self._adapter.predict(batch)
        except PredictorInputError:
            raise PredictorInputError("Invalid inference feature batch") from None
        except Exception:
            raise InferenceFailed("Inference prediction failed") from None

        try:
            prepared = []
            for prediction in predictions:
                decision = evaluate_alert(prediction, self._policy)
                prepared.append(CreateDetectionEvent(
                    event_id=f"experimental/{uuid4().hex}",
                    timestamp=datetime.now(timezone.utc),
                    source=source,
                    predicted_label=prediction.predicted_label,
                    model_name=prediction.model_name,
                    model_version=prediction.model_version,
                    confidence=prediction.confidence,
                    alert=decision.alert,
                    details={
                        "inference_mode": "experimental",
                        "anomaly_score": prediction.anomaly_score,
                        "classification": {
                            "reason": decision.classification.reason.value,
                            "severity": decision.classification.severity,
                        },
                        "anomaly": {
                            "reason": decision.anomaly.reason.value,
                            "severity": decision.anomaly.severity,
                        },
                    },
                ))
        except Exception:
            raise InferenceFailed("Inference alert or event preparation failed") from None

        saved = []
        for event in prepared:
            try:
                saved.append(events.create_event(event))
            except (DatabaseError, InvalidEventError) as error:
                # EventService commits each event separately. Report the committed prefix.
                status = 503 if isinstance(error, DatabaseUnavailable) else 500
                raise InferenceWriteFailed(status, tuple(item.event_id for item in saved)) from None
        return saved

    def prepare_replay_events(
        self, batch: FeatureBatch, *, source: str, replay_id: str, start_row: int
    ) -> list[DetectionEvent]:
        """Predict and apply APP alert policy without writing; replay repository owns the transaction."""
        try:
            predictions = self._adapter.predict(batch)
        except PredictorInputError:
            raise PredictorInputError("Invalid replay feature batch") from None
        except Exception:
            raise InferenceFailed("Replay prediction failed") from None

        try:
            prepared = []
            for offset, prediction in enumerate(predictions):
                decision = evaluate_alert(prediction, self._policy)
                prepared.append(CreateDetectionEvent(
                    event_id=f"replay/{replay_id}/{start_row + offset}",
                    timestamp=datetime.now(timezone.utc),
                    source=source,
                    predicted_label=prediction.predicted_label,
                    model_name=prediction.model_name,
                    model_version=prediction.model_version,
                    confidence=prediction.confidence,
                    alert=decision.alert,
                    details={
                        "inference_mode": "experimental",
                        "anomaly_score": prediction.anomaly_score,
                        "classification": {
                            "reason": decision.classification.reason.value,
                            "severity": decision.classification.severity,
                        },
                        "anomaly": {
                            "reason": decision.anomaly.reason.value,
                            "severity": decision.anomaly.severity,
                        },
                    },
                ))
            return [DetectionEvent.model_validate(item.model_dump()) for item in prepared]
        except Exception:
            raise InferenceFailed("Replay alert or event preparation failed") from None
