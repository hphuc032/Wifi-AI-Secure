"""Classifier evaluation on synthetic Validation, separate from AI-01 mock reports."""
from pathlib import Path
from time import perf_counter_ns

from sklearn.metrics import average_precision_score, confusion_matrix, roc_auc_score

from src.evaluation.evaluate import evaluate
from src.training.validation import Split, validate_split


def classification_metrics(*, truth, predictions, class_order, metadata,
                           scores=None, score_class_order=None, normal_label=None):
    report = evaluate(truth=truth, predictions=predictions, class_order=class_order,
                      metadata=metadata, scores=scores)
    classes = report["class_order"]
    if (scores is not None and
            (not isinstance(score_class_order, (list, tuple)) or list(score_class_order) != classes)):
        raise ValueError("score_class_order must match canonical class_order")
    if scores is None and score_class_order is not None:
        raise ValueError("score_class_order requires scores")
    if normal_label is not None and normal_label not in classes:
        raise ValueError("normal_label must belong to class_order")

    matrix = confusion_matrix(truth, predictions, labels=classes).tolist()
    supports = [sum(row) for row in matrix]
    totals = [sum(column) for column in zip(*matrix, strict=True)]
    per_class = {}
    normalized = []
    for i, label in enumerate(classes):
        tp, support, predicted = matrix[i][i], supports[i], totals[i]
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * tp / (support + predicted) if support + predicted else 0.0
        per_class[label] = {
            "precision": precision, "recall": recall, "f1": f1, "support": support,
            "undefined": [name for name, denominator in
                          (("precision", predicted), ("recall", support),
                           ("f1", support + predicted)) if not denominator],
        }
        normalized.append([count / support for count in matrix[i]] if support else
                          [None] * len(classes))

    reasons = {}
    fpr = None
    if normal_label is None:
        reasons["fpr"] = "normal_label not configured"
    else:
        i = classes.index(normal_label)
        if supports[i]:
            fpr = (supports[i] - matrix[i][i]) / supports[i]
        else:
            reasons["fpr"] = "Validation has no actual Normal samples"

    auc = {}
    missing_auc = {}
    n = len(truth)
    if scores is not None:
        for i, label in enumerate(classes):
            positives = [row == label for row in truth]
            if not 0 < supports[i] < n:
                missing_auc[label] = "requires positives and negatives"
                continue
            column = [row[i] for row in scores]
            auc[label] = {"roc_auc": float(roc_auc_score(positives, column)),
                          "average_precision": float(average_precision_score(positives, column))}
    for name in ("roc_auc", "average_precision"):
        if not auc:
            reasons[name] = ("scores unavailable" if scores is None else
                             "no class has both positives and negatives")

    report["metrics_status"] = "computed"
    report["metrics"] = {
        "accuracy": sum(matrix[i][i] for i in range(len(classes))) / n,
        **{f"macro_{key}": sum(row[key] for row in per_class.values()) / len(classes)
           for key in ("precision", "recall", "f1")},
        "weighted_f1": sum(row["f1"] * row["support"] for row in per_class.values()) / n,
        "per_class": per_class, "confusion_matrix": matrix,
        "row_normalized_confusion_matrix": normalized, "fpr": fpr,
        **{key: sum(row[key] for row in auc.values()) / len(auc) if auc else None
           for key in ("roc_auc", "average_precision")},
        "auc_by_class": auc, "auc_eligible_classes": list(auc),
        "auc_unavailable_by_class": missing_auc, "pr_auc_method": "average_precision",
        "inference_latency_ms": None, "artifact_size_bytes": None,
    }
    reasons.update(inference_latency_ms="predictions supplied without timing",
                   artifact_size_bytes="no artifact supplied")
    report["unavailable_reasons"] = reasons
    return report


def evaluate_validation(*, model, validation: Split, metadata, normal_label=None,
                        score_predictor=None, score_class_order=None,
                        artifact: Path | None = None):
    """Measure one predict batch. Optional scores are produced outside that timing."""
    required = {"model_name", "seed", "feature_names", "class_order", "label_mapping",
                "data_source", "split", "config", "git_sha", "dependencies"}
    if required - metadata.keys():
        raise ValueError("incomplete run metadata")
    if metadata["data_source"] != "synthetic" or metadata["split"] != "validation":
        raise ValueError("prototype only evaluates synthetic Validation")
    features = tuple(metadata["feature_names"])
    classes = tuple(metadata["class_order"])
    if metadata["label_mapping"] != {label: i for i, label in enumerate(classes)}:
        raise ValueError("label_mapping does not match canonical class_order")
    rows, truth = validate_split(validation, features, classes)
    start = perf_counter_ns()
    predictions = model.predict(rows)
    elapsed_ms = (perf_counter_ns() - start) / 1_000_000
    scores = score_predictor(rows) if score_predictor is not None else None
    report = classification_metrics(
        truth=truth, predictions=predictions, class_order=classes, metadata=metadata,
        scores=scores, score_class_order=score_class_order, normal_label=normal_label,
    )
    report["metrics"]["inference_latency_ms"] = elapsed_ms
    report["latency_batch_rows"] = len(rows)
    del report["unavailable_reasons"]["inference_latency_ms"]
    if artifact is not None:
        path = Path(artifact)
        if path.is_file():
            report["metrics"]["artifact_size_bytes"] = path.stat().st_size
            del report["unavailable_reasons"]["artifact_size_bytes"]
        else:
            report["unavailable_reasons"]["artifact_size_bytes"] = "artifact file unavailable"
    return report
