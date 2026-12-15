"""Train on Normal rows and tune and report on synthetic Validation only."""
from dataclasses import asdict
from importlib.metadata import version
from time import perf_counter

from src.evaluation.anomaly import evaluate_anomaly, select_threshold
from src.models.isolation_forest import IsolationForest, IsolationForestConfig
from src.training.train import TrainingConfig
from src.training.validation import Split, validate_git_sha, validate_split


def train_isolation_forest(*, config: TrainingConfig, train: Split, validation: Split,
                           normal_label: str, target_fpr: float, min_normal_support: int,
                           git_sha: str, model_config: IsolationForestConfig | None = None):
    validate_git_sha(git_sha)
    if normal_label not in config.class_order:
        raise ValueError("normal_label must belong to the configured canonical labels")
    feature_names = config.feature_names
    x_train, y_train = validate_split(train, feature_names, config.class_order)
    x_valid, y_valid = validate_split(validation, feature_names, config.class_order)
    normal_train = tuple(row for row, label in zip(x_train, y_train, strict=True)
                         if label == normal_label)
    if not normal_train:
        raise ValueError("no Normal Train rows")
    model = IsolationForest(feature_names, model_config)
    start = perf_counter()
    model.fit(normal_train, feature_names=feature_names, seed=config.seed)
    fit_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    scores = model.score(x_valid, feature_names=feature_names)
    inference_ms = (perf_counter() - start) * 1000
    selection = select_threshold(
        (score for score, label in zip(scores, y_valid, strict=True) if label == normal_label),
        target_fpr=target_fpr, min_normal_support=min_normal_support,
    )
    report = {
        "metadata": {
            "model_name": "isolation_forest", "git_sha": git_sha, "seed": config.seed,
            "config": asdict(model.config) | {"contamination": "auto", "n_jobs": 1},
            "data_source": "synthetic", "split": "validation",
            "feature_names": list(feature_names), "canonical_labels": list(config.class_order),
            "normal_label": normal_label, "train_rows": len(x_train),
            "normal_train_rows": len(normal_train), "fit_rows": len(normal_train),
            "excluded_train_rows": len(x_train) - len(normal_train), "validation_rows": len(x_valid),
            "preprocessing": "already_transformed_no_fit_in_ai09",
            "score_method": "-sklearn.IsolationForest.score_samples",
            "score_direction": "higher_is_more_anomalous", "score_normalization": None,
            "dependencies": {name: version(name) for name in ("scikit-learn", "numpy", "scipy")},
        },
        "threshold_selection": selection,
        "metrics": evaluate_anomaly(labels=y_valid, scores=scores, normal_label=normal_label,
                                    threshold=selection["threshold"]),
        "fit_wall_ms": fit_ms,
        "inference_latency_ms": inference_ms,
        "latency_measurement": "single_validation_batch_score_smoke",
    }
    return model, report
