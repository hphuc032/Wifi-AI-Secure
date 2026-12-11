import json
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from fixtures.synthetic import training_inputs
from run_ai10_experiment import experiment_inputs, markdown
from src.evaluation.anomaly import select_threshold
from src.models.feedforward import FeedForward
from src.models.isolation_forest import IsolationForest
from src.models.random_forest import RandomForest
from src.models.xgboost_classifier import XGBoost
from src.training.comparison import attack_probabilities, benchmark_classifier, compare_validation
from src.training.validation import Split
from test_ai09_isolation_forest import Untouched


SHA = "9dba8afd6e0fe65c7e0db7724ee1f0a5dbf8f994"


class ComparisonTests(unittest.TestCase):
    def test_benchmark_keeps_order_across_batch_boundary(self):
        class Classifier:
            class_order = ("A", "B")

            def predict(self, rows):
                return tuple("A" if row[0] else "B" for row in rows)

            def predict_proba(self, rows):
                return tuple((0.8, 0.2) if row[0] else (0.3, 0.7) for row in rows)

        rows = tuple((i % 2,) for i in range(513))
        model = Classifier()
        report = benchmark_classifier(model, rows, repeats=3)
        self.assertEqual(report["batch_rows"], [256, 256, 1])
        self.assertEqual(report["max_probability_delta"], 0)
        self.assertEqual(len(report["samples_ms"]), 3)
        self.assertEqual(report["class_order"], ["A", "B"])
        with patch.object(model, "predict", side_effect=lambda batch: ("A",) * (len(batch) - 1)):
            with self.assertRaisesRegex(ValueError, "predictions differ"):
                benchmark_classifier(model, rows)

    def test_models_share_splits_and_metrics_reproduce_without_test(self):
        args = experiment_inputs("overlap", 42)
        config, train, valid = (args[key] for key in ("config", "train", "validation"))
        args["config"], args["train"], args["validation"] = training_inputs((
            train.features, valid.features, Untouched(), train.labels, valid.labels, Untouched(),
            {"data_source": "synthetic", "feature_names": config.feature_names,
             "class_order": config.class_order, "generator_seed": config.seed},
        ))
        with ExitStack() as stack:
            fits = [stack.enter_context(patch.object(adapter, "fit", autospec=True,
                                                     side_effect=adapter.fit))
                    for adapter in (RandomForest, XGBoost, FeedForward, IsolationForest)]
            predictors = [
                stack.enter_context(patch.object(adapter, method, autospec=True,
                                                  side_effect=getattr(adapter, method)))
                for adapter, method in ((RandomForest, "predict_proba"), (XGBoost, "predict_proba"),
                                        (FeedForward, "predict_proba"), (IsolationForest, "score"))
            ]
            report = compare_validation(git_sha=SHA, **args)
        for fit in fits[:2]:
            fit.assert_called_once()
            self.assertEqual(fit.call_args.args[1:], (train.features, train.labels))
        self.assertEqual(fits[2].call_args.args[1:], (train, valid))
        self.assertEqual(fits[3].call_args.args[1], tuple(
            row for row, label in zip(train.features, train.labels, strict=True)
            if label == args["normal_label"]
        ))
        for predictor in predictors:
            predictor.assert_called_once()
            self.assertEqual(predictor.call_args.args[1], valid.features)
        multi = report["multiclass_classification"]
        binary = report["binary_detection"]
        self.assertEqual(set(binary), set(multi) | {"isolation_forest"})
        for model, metrics in multi.items():
            self.assertEqual(metrics["fpr"], binary[model]["fpr"])
            self.assertNotIn("macro_f1", binary[model])
        repeated = compare_validation(git_sha=SHA, **args)
        self.assertEqual(binary, repeated["binary_detection"])
        for model, metrics in multi.items():
            other = repeated["multiclass_classification"][model]
            self.assertEqual({k: v for k, v in metrics.items() if k != "inference_latency_ms"},
                             {k: v for k, v in other.items() if k != "inference_latency_ms"})
        json.dumps(report, allow_nan=False)
        self.assertEqual(markdown([report | {"fixture": "overlap"}]),
                         markdown([repeated | {"fixture": "overlap"}]))

    def test_missing_class_and_probability_column_order(self):
        self.assertAlmostEqual(attack_probabilities(((0.2, 0.7, 0.1),),
                                                   ("A", "N", "B"), "N")[0], 0.3)
        args = experiment_inputs("imbalanced", 42)
        valid = args["validation"]
        normal, absent = args["normal_label"], args["config"].class_order[-1]
        args["validation"] = Split(valid.features, tuple(normal if label == absent else label
                                                        for label in valid.labels), valid.feature_names)
        report = compare_validation(git_sha=SHA, **args)
        for metrics in report["multiclass_classification"].values():
            self.assertEqual(metrics["per_class"][absent]["support"], 0)
            self.assertNotIn(absent, metrics["auc_eligible_classes"])
        self.assertEqual(report["binary_detection"]["isolation_forest"]
                         ["threshold_selection"]["comparison"], ">")
        with self.assertRaisesRegex(ValueError, "normal_label"):
            compare_validation(git_sha=SHA, **(args | {"normal_label": "unknown"}))

    def test_threshold_edges(self):
        kwargs = {"min_normal_support": 1}
        zero = select_threshold((0.3, 0.3), target_fpr=0, **kwargs)
        self.assertEqual((zero["threshold"], zero["empirical_fpr"]), (0.3, 0))
        for alpha in (1, -0.01, float("nan"), float("inf"), True):
            with self.subTest(alpha=alpha), self.assertRaisesRegex(ValueError, "target_fpr"):
                select_threshold((0.3,), target_fpr=alpha, **kwargs)
        for score in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(score=score), self.assertRaisesRegex(ValueError, "finite"):
                select_threshold((score,), target_fpr=0, **kwargs)
        with self.assertRaisesRegex(ValueError, "support"):
            select_threshold((0.3,), target_fpr=0, min_normal_support=2)
