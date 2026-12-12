"""Separate classifier and anomaly interfaces for future adapters."""
from collections.abc import Sequence
from typing import Protocol, runtime_checkable

Matrix = tuple[tuple[int | float, ...], ...]


class Classifier(Protocol):
    def fit(self, features: Matrix, labels: tuple[str, ...], *, seed: int) -> None: ...
    def predict(self, features: Matrix) -> Sequence[str]: ...


@runtime_checkable
class EvaluationProvenance(Protocol):
    def evaluation_provenance(self) -> dict: ...


class AnomalyDetector(Protocol):
    def fit(self, normal_features: Matrix, *, seed: int) -> None: ...
    def score_samples(self, features: Matrix) -> Sequence[float]: ...
