"""Evaluation boundary for AI-04. Missing metrics serialize as null."""
import json
from collections.abc import Sequence

from src.training.validation import labels_in, names, numeric_row, require_sequence


def _check_json_keys(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("metadata object keys must be strings")
            _check_json_keys(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _check_json_keys(item)


def _snapshot_metadata(metadata: dict) -> dict:
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be a JSON object")
    try:
        encoded = json.dumps(metadata, allow_nan=False)
        _check_json_keys(metadata)
        return json.loads(encoded)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError(f"metadata must be a valid JSON object: {exc}") from exc


def evaluate(*, truth: Sequence[str], predictions: Sequence[str],
             class_order: Sequence[str], metadata: dict,
             scores: Sequence[Sequence[float]] | None = None) -> dict:
    classes = names(class_order, "class_order")
    expected = labels_in(truth, classes, "truth")
    actual = labels_in(predictions, classes, "predictions")
    if len(expected) != len(actual):
        raise ValueError("ground truth and prediction counts differ")
    if scores is not None:
        rows = require_sequence(scores, "scores")
        if len(rows) != len(actual):
            raise ValueError("score row count differs")
        for index, row in enumerate(rows):
            numeric_row(row, len(classes), f"scores[{index}]")
    return {
        "metadata": _snapshot_metadata(metadata),
        "class_order": list(classes),
        "sample_count": len(expected),
        "scores_supplied": scores is not None,
        "metrics_status": "not_implemented",
        "metrics": dict.fromkeys(("macro_f1", "per_class", "accuracy",
                                  "confusion_matrix", "fpr")),
    }
