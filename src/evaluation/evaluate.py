"""Evaluation boundary for AI-04. Missing metrics serialize as null."""
from collections.abc import Sequence
from math import isfinite

from src.training.validation import labels_in, names


def evaluate(*, truth: Sequence[str], predictions: Sequence[str],
             class_order: Sequence[str], metadata: dict,
             scores: Sequence[Sequence[float]] | None = None) -> dict:
    classes = names(class_order, "class_order")
    expected = labels_in(truth, classes)
    actual = labels_in(predictions, classes)
    if len(expected) != len(actual):
        raise ValueError("ground truth and prediction counts differ")
    if scores is not None:
        if len(scores) != len(actual):
            raise ValueError("score row count differs")
        for row in scores:
            if len(row) != len(classes) or any(
                type(value) not in (int, float) or
                (type(value) is float and not isfinite(value)) for value in row
            ):
                raise ValueError("scores must be finite and match class order width")
    return {
        "metadata": dict(metadata),
        "class_order": list(classes),
        "sample_count": len(expected),
        "scores_supplied": scores is not None,
        "metrics_status": "not_implemented",
        "metrics": dict.fromkeys(("macro_f1", "per_class", "accuracy",
                                  "confusion_matrix", "fpr")),
    }
