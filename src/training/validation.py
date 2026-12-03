"""Validate already transformed, ordered input without learning from it."""
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite

from src.models.base import Matrix


def names(values: Sequence[str], field: str) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{field} must be a sequence of names")
    result = tuple(values)
    if not result or any(not isinstance(value, str) or not value.strip() for value in result):
        raise ValueError(f"{field} must contain nonempty strings")
    if len(set(result)) != len(result):
        raise ValueError(f"{field} contains duplicate names")
    return result


def labels_in(values: Sequence[str], class_order: tuple[str, ...]) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise ValueError("labels must be a sequence")
    result = tuple(values)
    if not result or any(not isinstance(label, str) or label not in class_order for label in result):
        raise ValueError("labels must be nonempty and belong to the class mapping")
    return result


@dataclass(frozen=True)
class Split:
    features: Sequence[Sequence[int | float]]
    labels: Sequence[str]
    feature_names: Sequence[str]


def validate_split(split: Split, feature_names: tuple[str, ...],
                   class_order: tuple[str, ...]) -> tuple[Matrix, tuple[str, ...]]:
    actual = names(split.feature_names, "feature_names")
    if set(actual) != set(feature_names):
        raise ValueError("missing or unexpected feature names")
    if actual != feature_names:
        raise ValueError("feature order does not match schema")
    labels = labels_in(split.labels, class_order)
    if len(split.features) != len(labels):
        raise ValueError("feature and label row counts differ")
    rows = []
    for row in split.features:
        if len(row) != len(feature_names):
            raise ValueError("feature row width does not match schema")
        if any(type(value) not in (int, float) or
               (type(value) is float and not isfinite(value)) for value in row):
            raise ValueError("features must be finite numbers")
        rows.append(tuple(row))
    return tuple(rows), labels
