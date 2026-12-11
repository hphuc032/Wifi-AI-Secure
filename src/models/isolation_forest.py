"""Isolation Forest for already transformed, ordered features."""
from dataclasses import dataclass
from math import isfinite

from sklearn.ensemble import IsolationForest as SklearnIsolationForest
from sklearn.exceptions import NotFittedError

from src.training.validation import names, numeric_row, require_sequence


@dataclass(frozen=True)
class AnomalyResult:
    """Binary decision paired with an uncalibrated score; larger means more anomalous."""

    anomaly_score: float
    is_anomaly: bool


@dataclass(frozen=True)
class IsolationForestConfig:
    n_estimators: int = 100
    max_samples: int | str = "auto"

    def __post_init__(self):
        if type(self.n_estimators) is not int or self.n_estimators < 1:
            raise ValueError("n_estimators must be a positive integer")
        if self.max_samples != "auto" and (
            type(self.max_samples) is not int or self.max_samples < 1
        ):
            raise ValueError("max_samples must be auto or a positive integer")


class IsolationForest:
    def __init__(self, feature_names, config=None):
        self.feature_names = names(feature_names, "feature_names")
        self.config = IsolationForestConfig() if config is None else config
        if not isinstance(self.config, IsolationForestConfig):
            raise ValueError("config must be an IsolationForestConfig")
        self._model = None

    def _rows(self, features, feature_names):
        if names(feature_names, "feature_names") != self.feature_names:
            raise ValueError("feature schema or order mismatch")
        rows = require_sequence(features, "features")
        if not rows:
            raise ValueError("features must not be empty")
        return tuple(numeric_row(row, len(self.feature_names), f"features[{i}]")
                     for i, row in enumerate(rows))

    def fit(self, normal_features, *, feature_names, seed):
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("seed must be an integer in [0, 2**32)")
        rows = self._rows(normal_features, feature_names)
        if len(rows) < 2:
            raise ValueError("Isolation Forest requires at least two Normal Train rows")
        config = self.config
        if type(config.max_samples) is int and not 2 <= config.max_samples <= len(rows):
            raise ValueError("max_samples must be between two and the Normal Train count")
        model = SklearnIsolationForest(
            n_estimators=config.n_estimators, max_samples=config.max_samples,
            contamination="auto", random_state=seed, n_jobs=1,
        )
        model.fit(rows)
        self._model = model

    def score(self, features, *, feature_names):
        """Return negative sklearn score_samples, with larger values more anomalous."""
        if self._model is None:
            raise NotFittedError("fit Isolation Forest before scoring")
        rows = self._rows(features, feature_names)
        return tuple(-float(score) for score in self._model.score_samples(rows))

    def detect(self, features, *, feature_names, threshold) -> tuple[AnomalyResult, ...]:
        """Score once and apply the strict greater-than threshold without class labels."""
        if type(threshold) not in (int, float) or not isfinite(threshold):
            raise ValueError("threshold must be finite")
        return tuple(AnomalyResult(score, score > threshold)
                     for score in self.score(features, feature_names=feature_names))

    def predict(self, features, *, feature_names, threshold):
        return tuple(result.is_anomaly for result in
                     self.detect(features, feature_names=feature_names, threshold=threshold))
