"""Classifier evaluation on synthetic Validation, separate from AI-01 mock reports."""
from collections.abc import Iterable, Sequence
from math import isclose
from pathlib import Path
from time import perf_counter_ns

from sklearn.metrics import average_precision_score, confusion_matrix, roc_auc_score

from src.evaluation.evaluate import _snapshot_metadata, evaluate
from src.models.base import EvaluationProvenance
from src.training.validation import Split, labels_in, names, validate_git_sha, validate_split


def classification_metrics(*, truth, predictions, class_order, metadata,
                           scores=None, score_class_order=None, normal_label=None,
                           score_kind=None, prediction_rule="provided"):
    report = evaluate(truth=truth, predictions=predictions, class_order=class_order,
                      metadata=metadata, scores=scores)
    classes = report["class_order"]
    if (scores is not None and
            (not isinstance(score_class_order, (list, tuple)) or list(score_class_order) != classes)):
        raise ValueError("score_class_order must match canonical class_order")
    if scores is None and score_class_order is not None:
        raise ValueError("score_class_order requires scores")
    if score_kind not in (None, "probability", "decision"):
        raise ValueError("score_kind must be probability or decision")
    if prediction_rule not in ("provided", "argmax"):
        raise ValueError("prediction_rule must be provided or argmax")
    if scores is None and (score_kind is not None or prediction_rule == "argmax"):
        raise ValueError("score_kind and argmax require scores")
    if scores is not None:
        for i, row in enumerate(scores):
            if score_kind == "probability" and (
                any(not 0 <= value <= 1 for value in row)
                or not isclose(sum(row), 1.0, rel_tol=0, abs_tol=1e-6)
            ):
                raise ValueError(f"scores[{i}] must be probabilities summing to one")
            if prediction_rule == "argmax":
                winner = max(range(len(classes)), key=row.__getitem__)
                if predictions[i] != classes[winner]:
                    raise ValueError(f"predictions[{i}] disagrees with canonical argmax")
    report["score_kind"] = score_kind or ("unspecified" if scores is not None else None)
    report["prediction_rule"] = prediction_rule
    report["normal_label"] = normal_label
    if normal_label is not None and normal_label not in classes:
        raise ValueError("normal_label must belong to class_order")

    matrix = confusion_matrix(truth, predictions, labels=classes).tolist()
    return _finish_metrics(report, matrix, truth=truth, scores=scores)


def classification_metrics_batched(*, batches: Iterable[tuple[Sequence[str], Sequence[str]]],
                                   class_order: Sequence[str], metadata: dict,
                                   normal_label: str | None = None) -> dict:
    """Consume (truth, predictions) pairs once, retaining only K² counts.

    Pool counts before calculating ratios. Scores, AUC and timing are unavailable.
    Input labels must already use the caller's canonical class vocabulary.
    """
    classes = names(class_order, "class_order")
    if normal_label is not None and normal_label not in classes:
        raise ValueError("normal_label must belong to class_order")
    snapshot = _snapshot_metadata(metadata)
    index = {label: i for i, label in enumerate(classes)}
    matrix = [[0] * len(classes) for _ in classes]
    count = 0
    for truth, predictions in batches:
        expected = labels_in(truth, classes, "truth")
        actual = labels_in(predictions, classes, "predictions")
        if len(expected) != len(actual):
            raise ValueError("ground truth and prediction counts differ")
        for label, prediction in zip(expected, actual, strict=True):
            matrix[index[label]][index[prediction]] += 1
        count += len(expected)
    if not count:
        raise ValueError("at least one nonempty batch is required")
    if "validation_rows" in snapshot and (type(snapshot["validation_rows"]) is not int
                                           or snapshot["validation_rows"] != count):
        raise ValueError("metadata validation_rows does not match Validation")
    report = dict(metadata=snapshot, class_order=list(classes), sample_count=count,
                  scores_supplied=False, score_kind=None, prediction_rule="provided",
                  normal_label=normal_label)
    return _finish_metrics(report, matrix)


def _finish_metrics(report, matrix, *, truth=None, scores=None):
    classes = report["class_order"]
    normal_label = report["normal_label"]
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
    n = report["sample_count"]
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


def _validation_metadata(model, metadata):
    metadata = _snapshot_metadata(metadata)
    required = {"model_name", "seed", "feature_names", "class_order", "label_mapping",
                "data_source", "split", "config", "git_sha", "dependencies"}
    if required - metadata.keys():
        raise ValueError("incomplete run metadata")
    if metadata["data_source"] != "synthetic" or metadata["split"] != "validation":
        raise ValueError("prototype only evaluates synthetic Validation")
    validate_git_sha(metadata["git_sha"])
    if type(metadata["seed"]) is not int or not 0 <= metadata["seed"] < 2**32:
        raise ValueError("invalid metadata seed")
    if not isinstance(metadata["model_name"], str) or not metadata["model_name"].strip():
        raise ValueError("model_name must be a nonempty string")
    if not isinstance(metadata["config"], dict):
        raise ValueError("metadata config must be an object")
    dependencies = metadata["dependencies"]
    if not isinstance(dependencies, dict) or not dependencies or any(
        not key.strip() or not isinstance(value, str) or not value.strip()
        for key, value in dependencies.items()
    ):
        raise ValueError("metadata dependencies must contain version strings")
    features = names(metadata["feature_names"], "feature_names")
    classes = names(metadata["class_order"], "class_order")
    mapping = metadata["label_mapping"]
    if (not isinstance(mapping, dict) or any(type(code) is not int for code in mapping.values())
            or mapping != {label: i for i, label in enumerate(classes)}):
        raise ValueError("label_mapping does not match canonical class_order")
    for key, size in (("n_features", len(features)), ("n_classes", len(classes))):
        if key in metadata and (type(metadata[key]) is not int or metadata[key] != size):
            raise ValueError(f"metadata {key} does not match schema")
    has_provenance = issubclass(type(model), EvaluationProvenance)
    kind = metadata.get("model_kind")
    if kind not in ("trained", "mock"):
        raise ValueError("model_kind must be declared as trained or mock")
    if (kind == "trained") != has_provenance:
        raise ValueError("trained models require EvaluationProvenance; mocks must be declared explicitly")
    source = metadata.get("source_label_mapping")
    if source is not None and (
        not isinstance(source, dict) or set(source) != set(classes)
        or any(type(code) is not int or code < 0 for code in source.values())
        or len(set(source.values())) != len(source)
    ):
        raise ValueError("source_label_mapping must have unique nonnegative IDs for all classes")
    if has_provenance:
        provenance = model.evaluation_provenance()
        required_model_fields = {"feature_names", "class_order", "seed", "model_name", "config"}
        if not isinstance(provenance, dict) or required_model_fields - provenance.keys():
            raise ValueError("incomplete EvaluationProvenance from trained model")
        for field, actual in provenance.items():
            if field not in metadata or metadata[field] != actual:
                raise ValueError(f"run metadata {field} differs from fitted model")
    return metadata, features, classes


def evaluate_validation(*, model, validation: Split, metadata, normal_label=None,
                        score_predictor=None, score_class_order=None,
                        artifact: Path | None = None, score_kind=None,
                        prediction_rule="provided"):
    """Smoke timing for one predict batch, excluding the optional score call."""
    metadata, features, classes = _validation_metadata(model, metadata)
    rows, truth = validate_split(validation, features, classes)
    if "validation_rows" in metadata and (type(metadata["validation_rows"]) is not int
                                          or metadata["validation_rows"] != len(rows)):
        raise ValueError("metadata validation_rows does not match Validation")
    start = perf_counter_ns()
    predictions = model.predict(rows)
    elapsed_ms = (perf_counter_ns() - start) / 1_000_000
    scores = score_predictor(rows) if score_predictor is not None else None
    report = classification_metrics(
        truth=truth, predictions=predictions, class_order=classes, metadata=metadata,
        scores=scores, score_class_order=score_class_order, normal_label=normal_label,
        score_kind=score_kind, prediction_rule=prediction_rule,
    )
    report["metrics"]["inference_latency_ms"] = elapsed_ms
    report["latency_batch_rows"] = len(rows)
    report["latency_measurement"] = "single_predict_batch_smoke"
    del report["unavailable_reasons"]["inference_latency_ms"]
    if artifact is not None:
        path = Path(artifact)
        if path.is_file():
            report["metrics"]["artifact_size_bytes"] = path.stat().st_size
            del report["unavailable_reasons"]["artifact_size_bytes"]
        else:
            report["unavailable_reasons"]["artifact_size_bytes"] = "artifact file unavailable"
    return report
