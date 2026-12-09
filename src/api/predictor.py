"""Application-owned predictor for synthetic integration fixtures."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite

from src.api.schemas import PredictionRecord


MOCK_FEATURE_NAMES = ("fixture_left", "fixture_right")
MOCK_SCHEMA_VERSION = "mock-features-v1"
MOCK_MODEL_NAME = "app_mock_predictor"
MOCK_MODEL_VERSION = "1.0.0"
MOCK_LABELS = ("MOCK_BASELINE", "MOCK_SIGNAL")


@dataclass(frozen=True)
class MockFeatureBatch:
    """Ordered column metadata and positional rows for the mock schema."""

    schema_version: str
    feature_names: Sequence[str]
    rows: Sequence[Sequence[int | float]]


class MockPredictor:
    """Return one validated prediction per synthetic row in input order."""

    def predict(self, features: MockFeatureBatch) -> list[PredictionRecord]:
        if not isinstance(features, MockFeatureBatch):
            raise ValueError("features must be a MockFeatureBatch")
        if features.schema_version != MOCK_SCHEMA_VERSION:
            raise ValueError(f"expected feature schema version {MOCK_SCHEMA_VERSION}")

        names = features.feature_names
        if not isinstance(names, (tuple, list)) or any(type(name) is not str for name in names):
            raise ValueError("feature_names must be a list or tuple of strings")
        if len(set(names)) != len(names):
            raise ValueError("duplicate feature names")
        missing = set(MOCK_FEATURE_NAMES).difference(names)
        unexpected = set(names).difference(MOCK_FEATURE_NAMES)
        if missing or unexpected:
            raise ValueError(f"feature names mismatch: missing={sorted(missing)}, unexpected={sorted(unexpected)}")
        if tuple(names) != MOCK_FEATURE_NAMES:
            raise ValueError(f"feature order must be {MOCK_FEATURE_NAMES}")

        if not isinstance(features.rows, (tuple, list)):
            raise ValueError("rows must be a list or tuple")
        predictions = []
        for index, row in enumerate(features.rows):
            if not isinstance(row, (tuple, list)) or len(row) != len(MOCK_FEATURE_NAMES):
                raise ValueError(f"row {index} must contain exactly {len(MOCK_FEATURE_NAMES)} values")
            for name, value in zip(MOCK_FEATURE_NAMES, row, strict=True):
                if type(value) not in (int, float) or (type(value) is float and not isfinite(value)):
                    raise ValueError(f"row {index} feature {name} must be a finite int or float")
            left, right = row
            baseline, signal = MOCK_LABELS
            predictions.append(
                PredictionRecord(
                    predicted_label=signal if left > right else baseline,
                    model_name=MOCK_MODEL_NAME,
                    model_version=MOCK_MODEL_VERSION,
                )
            )
        return predictions
