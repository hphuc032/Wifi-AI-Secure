"""Evaluate fixed prototype configurations on identical Train/Validation inputs."""
from collections import Counter
from dataclasses import asdict
from importlib.metadata import version
from platform import python_version
from statistics import median

import numpy as np
from time import perf_counter

from src.evaluation.anomaly import binary_detection_metrics
from src.evaluation.classification import classification_metrics
from src.models.feedforward import FeedForward
from src.models.random_forest import RandomForest
from src.models.xgboost_classifier import XGBoost
from src.training.isolation_forest import train_isolation_forest
from src.training.train import prepare_splits
from src.training.validation import Split, names, validate_git_sha


def attack_probabilities(probabilities, class_order, normal_label):
    if normal_label not in class_order:
        raise ValueError("normal_label must belong to class_order")
    attack_columns = tuple(i for i, label in enumerate(class_order) if label != normal_label)
    return tuple(sum(row[i] for i in attack_columns) for row in probabilities)


def benchmark_classifier(model, rows, *, batch_size=256, repeats=5):
    """Compare ordered outputs and measure warm predict-only latency on identical rows."""
    if not rows or type(batch_size) is not int or batch_size < 1:
        raise ValueError("benchmark needs rows and a positive integer batch size")
    if type(repeats) is not int or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    batches = tuple(rows[start:start + batch_size] for start in range(0, len(rows), batch_size))
    full = tuple(model.predict(rows))
    chunked = tuple(label for batch in batches for label in model.predict(batch))
    if len(full) != len(rows) or full != chunked:
        raise ValueError("full and chunked predictions differ")
    scores = np.asarray(model.predict_proba(rows))
    chunk_scores = np.concatenate([model.predict_proba(batch) for batch in batches])
    if (scores.shape != (len(rows), len(model.class_order)) or chunk_scores.shape != scores.shape
            or not np.isfinite(scores).all()
            or not np.allclose(scores, chunk_scores, atol=1e-6, rtol=0)):
        raise ValueError("full and chunked probability outputs differ")
    samples = []
    for _ in range(repeats):
        start = perf_counter()
        for batch in batches:
            model.predict(batch)
        samples.append((perf_counter() - start) * 1000)
    return {
        "rows": len(rows), "batch_size": batch_size, "batch_rows": [len(batch) for batch in batches],
        "samples_ms": samples, "median_ms": median(samples), "min_ms": min(samples),
        "max_ms": max(samples), "max_probability_delta": float(np.max(np.abs(scores - chunk_scores))),
        "class_order": list(model.class_order),
        "measurement": "warm_predict_only_all_chunks_excludes_fit_preprocessing_and_io",
    }


def compare_validation(*, config, train, validation, normal_label, git_sha,
                       train_ids, validation_ids, fixture_version, target_fpr, min_normal_support,
                       benchmark_repeats=None, on_evaluated=None):
    """Use supplied transformed splits. Test data is outside this interface."""
    validate_git_sha(git_sha)
    classes = config.class_order
    if normal_label not in classes:
        raise ValueError("normal_label must belong to class_order")
    x_train, y_train, x_valid, y_valid, base = prepare_splits(
        config=config, train=train, validation=validation,
    )
    train_ids = names(train_ids, "train_ids")
    validation_ids = names(validation_ids, "validation_ids")
    if (len(train_ids) != len(x_train) or len(validation_ids) != len(x_valid)
            or set(train_ids).intersection(validation_ids)):
        raise ValueError("split IDs must match row counts and be disjoint")
    dependencies = {name: version(name) for name in
                    ("scikit-learn", "numpy", "scipy", "xgboost", "torch", "joblib", "threadpoolctl")}
    metadata = base | {
        "git_sha": git_sha, "fixture_version": fixture_version, "python_version": python_version(),
        "class_order": list(classes), "normal_label": normal_label,
        "label_mapping": {label: i for i, label in enumerate(classes)},
        "dependencies": dependencies,
        "train_ids": list(train_ids), "validation_ids": list(validation_ids),
        "feature_dtype": "ordered numeric rows; prototype fixture uses Python float",
        "class_distribution": {name: dict(Counter(labels)) for name, labels in
                               (("train", y_train), ("validation", y_valid))},
    }
    multiclass, binary, runs = {}, {}, {}
    train = Split(x_train, y_train, config.feature_names)
    validation = Split(x_valid, y_valid, config.feature_names)
    for name, adapter in (("random_forest", RandomForest), ("xgboost", XGBoost),
                          ("feedforward", FeedForward)):
        model = adapter(config.feature_names, classes)
        start = perf_counter()
        if name == "feedforward":
            model.fit(train, validation, seed=config.seed)
        else:
            model.fit(x_train, y_train, seed=config.seed)
        fit_ms = (perf_counter() - start) * 1000
        start = perf_counter()
        scores = model.predict_proba(x_valid)
        predictions = tuple(classes[max(range(len(classes)), key=row.__getitem__)] for row in scores)
        latency_ms = (perf_counter() - start) * 1000
        runs[name] = {
            "model_name": name, "model_version": f"synthetic-prep@{git_sha}",
            "config": asdict(model.config), "fit_wall_ms": fit_ms,
            "inference_latency_ms": latency_ms, "artifact_size_bytes": None,
            "latency_measurement": "single_validation_batch_probability_and_argmax_smoke",
        }
        if benchmark_repeats is not None:
            # Repeat validation rows only for timing; official metric denominators stay intact.
            probe = tuple(x_valid[i % len(x_valid)] for i in range(513))
            runs[name]["benchmark"] = benchmark_classifier(model, probe, repeats=benchmark_repeats)
        if name == "feedforward":
            runs[name]["checkpoint"] = model.training_summary
        multiclass[name] = classification_metrics(
            truth=y_valid, predictions=predictions, class_order=classes, metadata={},
            scores=scores, score_class_order=classes, normal_label=normal_label,
            score_kind="probability", prediction_rule="argmax",
        )["metrics"]
        multiclass[name]["inference_latency_ms"] = latency_ms
        binary[name] = binary_detection_metrics(
            labels=y_valid, scores=attack_probabilities(scores, classes, normal_label),
            normal_label=normal_label, decisions=tuple(label != normal_label for label in predictions),
        ) | {
            "decision_policy": "canonical_argmax_then_non_normal",
            "score_semantics": "sum_of_non_normal_probability_columns_uncalibrated",
        }
        if on_evaluated is not None:
            on_evaluated(name, model, predictions)
    _, anomaly = train_isolation_forest(
        config=config, train=train, validation=validation, normal_label=normal_label,
        target_fpr=target_fpr, min_normal_support=min_normal_support, git_sha=git_sha,
    )
    runs["isolation_forest"] = {
        **anomaly["metadata"], "model_version": f"synthetic-prep@{git_sha}",
        "fit_wall_ms": anomaly["fit_wall_ms"], "inference_latency_ms": anomaly["inference_latency_ms"],
        "latency_measurement": anomaly["latency_measurement"], "artifact_size_bytes": None,
    }
    binary["isolation_forest"] = anomaly["metrics"] | {
        "decision_policy": "anomaly_score_strictly_greater_than_threshold",
        "score_semantics": "negative_sklearn_score_samples_not_probability",
        "threshold_selection": anomaly["threshold_selection"],
    }
    return {"metadata": metadata, "models": runs,
            "multiclass_classification": multiclass, "binary_detection": binary}
