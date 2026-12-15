"""Synthetic, label-only regression for the bounded-memory evaluator."""
import json

import pytest

from src.evaluation.classification import classification_metrics, classification_metrics_batched


@pytest.mark.parametrize("size", [1, 255, 256, 257, 1024])
def test_partition_invariance(size):
    classes = ("rare", "ok", "other", "absent")
    truth = ["rare"] + ["ok"] * 509 + ["other"] * 3
    predicted = ["other"] + ["ok"] * 508 + ["rare"] * 4
    options = dict(class_order=classes, normal_label="ok", metadata={"validation_rows": 513})
    batches = ((truth[i:i+size], predicted[i:i+size]) for i in range(0, 513, size))
    report = classification_metrics_batched(batches=batches, **options)
    assert report == classification_metrics(truth=truth, predictions=predicted, **options)
    assert report["metrics"]["fpr"] == 1 / 509
    assert report["metrics"]["per_class"]["absent"]["support"] == 0
    assert report["metrics"]["average_precision"] is None
    json.dumps(report, allow_nan=False)


def test_reused_buffers_and_missing_normal():
    def batches():
        row = ["a"]
        yield row, row
        row[0] = "b"
        yield row, row

    report = classification_metrics_batched(
        batches=batches(), class_order=("b", "a", "n"), normal_label="n", metadata={})
    assert report["metrics"]["confusion_matrix"] == [[1, 0, 0], [0, 1, 0], [0, 0, 0]]
    assert report["metrics"]["fpr"] is None
    assert "fpr" in report["unavailable_reasons"]


@pytest.mark.parametrize("batches", [
    [], [([], [])], [(["a"], ["a"]), (["a"], ["b"])],
    [(["a", "a"], ["a"])], [("a", "a")],
])
def test_reject_invalid_batch(batches):
    with pytest.raises(ValueError):
        classification_metrics_batched(batches=batches, class_order=("a", "n"), metadata={})


@pytest.mark.parametrize("count", [True, 2, 1.0])
def test_reject_inconsistent_provenance(count):
    with pytest.raises(ValueError, match="validation_rows"):
        classification_metrics_batched(batches=[(["a"], ["a"])], class_order=["a", "n"],
                                       metadata={"validation_rows": count})
