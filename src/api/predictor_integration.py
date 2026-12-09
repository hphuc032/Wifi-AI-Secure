"""Validate the application boundary for an explicitly injected predictor."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, StrictBool, ValidationError, model_validator

from src.api.schemas import AnomalyScore, NonBlankString, PredictionRecord


FeatureMatrix = tuple[tuple[int | float, ...], ...]


class _MetadataModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")


class FeatureColumn(_MetadataModel):
    name: NonBlankString
    dtype: Literal["int", "float"]


class AnomalyMetadata(_MetadataModel):
    direction: Literal["higher", "lower"]
    minimum: AnomalyScore | None
    maximum: AnomalyScore | None

    @model_validator(mode="after")
    def validate_bounds(self) -> "AnomalyMetadata":
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("anomaly minimum must not exceed maximum")
        return self


class PredictorMetadata(_MetadataModel):
    model_name: NonBlankString
    model_version: NonBlankString
    feature_schema_version: NonBlankString
    preprocessing_version: NonBlankString
    features: tuple[FeatureColumn, ...]
    canonical_labels: tuple[NonBlankString, ...]
    confidence_calibrated: StrictBool
    anomaly: AnomalyMetadata | None

    @model_validator(mode="after")
    def validate_schema(self) -> "PredictorMetadata":
        names = {column.name for column in self.features}
        if not names or len(names) != len(self.features):
            raise ValueError("feature names must be nonempty and unique")
        if not self.canonical_labels or len(set(self.canonical_labels)) != len(self.canonical_labels):
            raise ValueError("canonical labels must be nonempty and unique")
        return self


@dataclass(frozen=True)
class FeatureBatch:
    schema_version: str
    preprocessing_version: str
    feature_names: Sequence[str]
    rows: Sequence[Sequence[int | float]]


class Predictor(Protocol):
    @property
    def metadata(self) -> PredictorMetadata: ...

    def predict(
        self, features: FeatureMatrix
    ) -> Sequence[PredictionRecord | Mapping[str, object]]:
        """Return one record per input row in the same order."""
        ...


class PredictorUnavailable(RuntimeError):
    """The caller has no predictor implementation available."""


class PredictorMetadataError(ValueError):
    """Bundle metadata is invalid or mismatches the expected metadata."""


class PredictorInputError(ValueError):
    """A feature batch violates the declared input schema."""


class PredictorOutputError(ValueError):
    """A prediction batch violates the declared output schema."""


class PredictorAdapter:
    def __init__(self, predictor: Predictor | None, *, expected: PredictorMetadata) -> None:
        if predictor is None:
            raise PredictorUnavailable("no predictor implementation is configured")
        try:
            self._metadata = PredictorMetadata.model_validate(expected)
            declared = PredictorMetadata.model_validate(predictor.metadata)
        except ValidationError as exc:
            raise PredictorMetadataError("invalid predictor metadata") from exc
        if (declared.model_name, declared.model_version) != (
            self._metadata.model_name, self._metadata.model_version
        ):
            raise PredictorMetadataError("bundle model name/version mismatch")
        if declared != self._metadata:
            raise PredictorMetadataError("bundle metadata does not match expected metadata")
        self._predictor = predictor

    def predict(self, batch: FeatureBatch) -> list[PredictionRecord]:
        rows = self._validate_input(batch)
        if not rows:
            return []
        records = self._predictor.predict(rows)
        if not isinstance(records, Sequence) or isinstance(records, (str, bytes, bytearray)):
            raise PredictorOutputError("predictor must return a sequence of records")
        if len(records) != len(rows):
            raise PredictorOutputError(f"expected {len(rows)} predictions, got {len(records)}")
        return [self._validate_record(record, index) for index, record in enumerate(records)]

    def _validate_input(self, batch: FeatureBatch) -> FeatureMatrix:
        if not isinstance(batch, FeatureBatch):
            raise PredictorInputError("expected a FeatureBatch")
        if batch.schema_version != self._metadata.feature_schema_version:
            raise PredictorInputError("feature schema version mismatch")
        if batch.preprocessing_version != self._metadata.preprocessing_version:
            raise PredictorInputError("preprocessing version mismatch")
        columns = self._metadata.features
        names = batch.feature_names
        if not isinstance(names, (tuple, list)) or any(type(name) is not str for name in names):
            raise PredictorInputError("feature_names must be a list or tuple of strings")
        expected_names = tuple(column.name for column in columns)
        if len(names) != len(set(names)) or set(names) != set(expected_names):
            raise PredictorInputError("feature names are missing, unexpected, or duplicated")
        if tuple(names) != expected_names:
            raise PredictorInputError("feature order mismatch")
        if not isinstance(batch.rows, (tuple, list)):
            raise PredictorInputError("rows must be a list or tuple")
        rows = []
        for index, row in enumerate(batch.rows):
            if not isinstance(row, (tuple, list)) or len(row) != len(columns):
                raise PredictorInputError(f"row {index} must contain {len(columns)} values")
            for column, value in zip(columns, row, strict=True):
                valid = type(value) is int if column.dtype == "int" else (
                    type(value) is float and isfinite(value)
                )
                if not valid:
                    raise PredictorInputError(
                        f"row {index} feature {column.name} must be a finite {column.dtype}"
                    )
            rows.append(tuple(row))
        return tuple(rows)

    def _validate_record(self, record: object, index: int) -> PredictionRecord:
        if isinstance(record, PredictionRecord):
            # Revalidate instances that may have been mutated or built without validation.
            record = vars(record) | (record.model_extra or {})
        try:
            prediction = PredictionRecord.model_validate(record)
        except ValidationError as exc:
            raise PredictorOutputError(f"prediction {index} is malformed") from exc
        metadata = self._metadata
        if (prediction.model_name, prediction.model_version) != (
            metadata.model_name, metadata.model_version
        ):
            raise PredictorOutputError(f"prediction {index} model name/version mismatch")
        if prediction.predicted_label not in metadata.canonical_labels:
            raise PredictorOutputError(f"prediction {index} has an unknown canonical label")
        if prediction.confidence is not None and not metadata.confidence_calibrated:
            raise PredictorOutputError(f"prediction {index} has undeclared calibrated confidence")
        score = prediction.anomaly_score
        if score is not None:
            anomaly = metadata.anomaly
            if anomaly is None:
                raise PredictorOutputError(f"prediction {index} has undeclared anomaly score")
            if ((anomaly.minimum is not None and score < anomaly.minimum)
                    or (anomaly.maximum is not None and score > anomaly.maximum)):
                raise PredictorOutputError(f"prediction {index} anomaly score is outside declared bounds")
        return prediction
