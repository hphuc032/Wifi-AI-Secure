"""Separate classifier and anomaly interfaces for future adapters."""
from collections.abc import Sequence
from typing import Protocol

Matrix = tuple[tuple[int | float, ...], ...]


class Classifier(Protocol):
    def fit(self, features: Matrix, labels: tuple[str, ...], *, seed: int) -> None: ...
    def predict(self, features: Matrix) -> Sequence[str]: ...


class AnomalyDetector(Protocol):
    def fit(self, normal_features: Matrix, *, seed: int) -> None: ...
    def score_samples(self, features: Matrix) -> Sequence[float]: ...
