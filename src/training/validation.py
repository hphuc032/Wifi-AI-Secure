"""Validate already transformed, ordered input without learning from it."""
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from re import fullmatch

from src.models.base import Matrix


def validate_git_sha(git_sha: str) -> None:
    if not isinstance(git_sha, str) or not fullmatch(r"[0-9a-f]{40}", git_sha):
        raise ValueError("git_sha must be a full lowercase Git commit SHA")


def require_sequence(values: object, field: str) -> Sequence:
    if (not isinstance(values, Sequence)
            or isinstance(values, (str, bytes, bytearray, memoryview))):
        raise ValueError(f"{field} must be an ordered sequence")
    return values


def numeric_row(values: object, width: int, field: str) -> tuple[int | float, ...]:
    row = tuple(require_sequence(values, field))
    if len(row) != width:
        raise ValueError(f"{field} width does not match schema")
    if any(type(value) not in (int, float)
           or (type(value) is float and not isfinite(value)) for value in row):
        raise ValueError(f"{field} must contain finite numbers")
    return row


def names(values: Sequence[str], field: str) -> tuple[str, ...]:
    result = tuple(require_sequence(values, field))
    if not result or any(not isinstance(value, str) or not value.strip() for value in result):
        raise ValueError(f"{field} must contain nonempty strings")
    if len(set(result)) != len(result):
        raise ValueError(f"{field} contains duplicate names")
    return result


def labels_in(values: Sequence[str], class_order: tuple[str, ...],
              field: str = "labels") -> tuple[str, ...]:
    result = tuple(require_sequence(values, field))
    if not result or any(not isinstance(label, str) or label not in class_order for label in result):
        raise ValueError(f"{field} must be nonempty and belong to the class mapping")
    return result


@dataclass(frozen=True)
class Split:
    features: Sequence[Sequence[int | float]]
    labels: Sequence[str]
    feature_names: Sequence[str]


def validate_split(split: Split, feature_names: tuple[str, ...],
                   class_order: tuple[str, ...]) -> tuple[Matrix, tuple[str, ...]]:
    if not isinstance(split, Split):
        raise ValueError("input must be a Split")
    actual = names(split.feature_names, "feature_names")
    if set(actual) != set(feature_names):
        raise ValueError("missing or unexpected feature names")
    if actual != feature_names:
        raise ValueError("feature order does not match schema")
    labels = labels_in(split.labels, class_order)
    rows = require_sequence(split.features, "features")
    if len(rows) != len(labels):
        raise ValueError("feature and label row counts differ")
    return tuple(numeric_row(row, len(feature_names), f"features[{index}]")
                 for index, row in enumerate(rows)), labels
