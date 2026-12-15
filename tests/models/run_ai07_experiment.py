"""Compare RF and XGBoost smoke runs on two synthetic Validation splits."""
import json
from random import Random
import subprocess

from fixtures.synthetic import build_dataset, training_inputs
from src.evaluation.classification import evaluate_validation
from src.training.random_forest import train_random_forest
from src.training.validation import Split
from src.training.xgboost_classifier import train_xgboost


def overlap(split, class_order, seed):
    rng = Random(seed)
    centers = {label: i for i, label in enumerate(class_order)}
    rows = []
    for row, label in zip(split.features, split.labels, strict=True):
        i = centers[label]
        rows.append(tuple(value - 2 * i + 0.28 * i + rng.gauss(0, 0.35) for value in row))
    return Split(tuple(rows), split.labels, split.feature_names)


def main():
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    config, train, valid = training_inputs(build_dataset(
        seed=42, n_features=5, train_counts=(96, 36, 12), valid_counts=(36, 16, 8)
    ))
    normal = "synthetic_class_0"
    for name, x_train, x_valid in (
        ("separated", train, valid),
        ("overlap", overlap(train, config.class_order, 728), overlap(valid, config.class_order, 729)),
    ):
        rf, baseline = train_random_forest(config=config, train=x_train, validation=x_valid,
                                           git_sha=sha)
        rf_report = evaluate_validation(
            model=rf, validation=x_valid, metadata=baseline["metadata"], normal_label=normal,
            score_predictor=rf.predict_proba, score_class_order=config.class_order,
            score_kind="probability", prediction_rule="argmax",
        )
        _, xgb_report = train_xgboost(config=config, train=x_train, validation=x_valid,
                                      git_sha=sha, normal_label=normal)
        print(json.dumps({"fixture": name, "random_forest": rf_report, "xgboost": xgb_report},
                         allow_nan=False))


if __name__ == "__main__":
    main()
