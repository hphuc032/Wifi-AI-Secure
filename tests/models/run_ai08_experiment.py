"""Compare classifiers on the same synthetic Train and Validation."""
import json
import subprocess
from time import perf_counter
from unittest.mock import patch

from fixtures.synthetic import build_dataset, training_inputs
from run_ai07_experiment import overlap
from src.evaluation.classification import evaluate_validation
from src.models.random_forest import RandomForest
from src.models.xgboost_classifier import XGBoost
from src.training.feedforward import train_feedforward
from src.training.random_forest import train_random_forest
from src.training.xgboost_classifier import train_xgboost


def timed_training(adapter, train_runner, kwargs):
    original = adapter.fit
    fit_times = []

    def timed_fit(self, *args, **params):
        started = perf_counter()
        result = original(self, *args, **params)
        fit_times.append((perf_counter() - started) * 1000)
        return result

    with patch.object(adapter, "fit", timed_fit):
        model, report = train_runner(**kwargs)
    report["metadata"]["fit_wall_ms"], = fit_times
    return model, report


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
        kwargs = dict(config=config, train=x_train, validation=x_valid, git_sha=sha)
        rf, baseline = timed_training(RandomForest, train_random_forest, kwargs)
        rf_report = evaluate_validation(
            model=rf, validation=x_valid, metadata=baseline["metadata"], normal_label=normal,
            score_predictor=rf.predict_proba, score_class_order=config.class_order,
            score_kind="probability", prediction_rule="argmax",
        )
        kwargs["normal_label"] = normal
        _, xgb_report = timed_training(XGBoost, train_xgboost, kwargs)
        _, ff_report = train_feedforward(**kwargs)
        print(json.dumps({"fixture": name, "random_forest": rf_report, "xgboost": xgb_report,
                          "feedforward": ff_report}, allow_nan=False))


if __name__ == "__main__":
    main()
