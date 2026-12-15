import json
import unittest
from unittest.mock import patch

from sklearn.ensemble import IsolationForest as SklearnIsolationForest
from sklearn.exceptions import NotFittedError

from fixtures.synthetic import training_inputs
from run_ai09_experiment import fixture
from src.evaluation.anomaly import evaluate_anomaly, select_threshold
from src.models.isolation_forest import IsolationForest, IsolationForestConfig
from src.training.isolation_forest import train_isolation_forest
from src.training.validation import Split


SHA = "172175f50c961b37505df6f1077b1651080a79e9"


class Untouched:
    def __iter__(self):
        raise AssertionError("Test was read")

    def __len__(self):
        raise AssertionError("Test was read")


class IsolationForestTests(unittest.TestCase):
    def run_training(self, config, train, validation, normal_label=None):
        return train_isolation_forest(
            config=config, train=train, validation=validation,
            normal_label=normal_label or config.class_order[0], target_fpr=0.05,
            min_normal_support=2, git_sha=SHA, model_config=IsolationForestConfig(n_estimators=12),
        )

    def test_fit_uses_exact_normal_train_rows_and_threshold_uses_only_normal_validation(self):
        config, train, valid = fixture(1.25)
        normal = config.class_order[1]
        _, train, valid = training_inputs((
            train.features, valid.features, Untouched(), train.labels, valid.labels,
            Untouched(), {"data_source": "synthetic", "feature_names": config.feature_names,
                          "class_order": config.class_order, "generator_seed": config.seed},
        ))
        with patch.object(SklearnIsolationForest, "fit", autospec=True,
                          side_effect=SklearnIsolationForest.fit) as fit:
            model, report = self.run_training(config, train, valid, normal)
        fit.assert_called_once()
        self.assertEqual(fit.call_args.args[1], tuple(
            row for row, label in zip(train.features, train.labels, strict=True) if label == normal
        ))
        scores = model.score(valid.features, feature_names=config.feature_names)
        self.assertEqual(report["threshold_selection"], select_threshold(
            (s for s, label in zip(scores, valid.labels, strict=True) if label == normal),
            target_fpr=0.05, min_normal_support=2,
        ))
        self.assertEqual(report["metadata"]["normal_label"], normal)
        self.assertEqual(report["metadata"]["fit_rows"], train.labels.count(normal))
        self.assertEqual(report["metadata"]["git_sha"], SHA)
        self.assertEqual(report["metadata"]["seed"], config.seed)
        self.assertEqual(report["metadata"]["feature_names"], list(config.feature_names))
        json.dumps(report, allow_nan=False)

    def test_missing_groups(self):
        config, train, valid = fixture(4)
        normal, attack = config.class_order
        only_attack_train = Split(train.features, (attack,) * len(train.labels), train.feature_names)
        with self.assertRaisesRegex(ValueError, "no Normal Train"):
            self.run_training(config, only_attack_train, valid)
        attack_valid = Split(valid.features, (attack,) * len(valid.labels), valid.feature_names)
        with self.assertRaisesRegex(ValueError, "Normal Validation support"):
            self.run_training(config, train, attack_valid)
        normal_valid = Split(valid.features, (normal,) * len(valid.labels), valid.feature_names)
        _, report = self.run_training(config, train, normal_valid)
        self.assertEqual(report["metrics"]["missing_validation_groups"], ["Attack"])
        for key in ("recall", "f1", "fnr", "roc_auc", "average_precision"):
            self.assertIsNone(report["metrics"][key])

    def test_score_direction_threshold_boundary_and_reproducibility(self):
        config, train, valid = fixture(1.25)
        model, report = self.run_training(config, train, valid)
        repeated, other = self.run_training(config, train, valid)
        values = model.score(valid.features, feature_names=config.feature_names)
        self.assertEqual(values, repeated.score(valid.features, feature_names=config.feature_names))
        self.assertEqual(values, tuple(-x for x in model._model.score_samples(valid.features)))
        self.assertEqual(report["threshold_selection"], other["threshold_selection"])
        self.assertEqual(model.predict(valid.features[:1], feature_names=config.feature_names,
                                       threshold=values[0]), (False,))
        detections = model.detect(valid.features, feature_names=config.feature_names,
                                  threshold=values[0])
        self.assertEqual(tuple(item.anomaly_score for item in detections), values)
        self.assertEqual(tuple(item.is_anomaly for item in detections),
                         tuple(value > values[0] for value in values))
        self.assertFalse(detections[0].is_anomaly)
        selection = select_threshold([0.2, 0.3, 0.3, 0.4], target_fpr=0.25, min_normal_support=4)
        self.assertEqual(selection["threshold"], 0.3)
        self.assertEqual(selection["normal_false_positives"], 1)

    def test_dynamic_schema_and_bad_input(self):
        model = IsolationForest(("one", "two"))
        for method in (lambda: model.score(((1, 2),), feature_names=("one", "two")),
                       lambda: model.predict(((1, 2),), feature_names=("one", "two"), threshold=1)):
            with self.assertRaises(NotFittedError):
                method()
        model.fit(((1, 2), (2, 3)), feature_names=("one", "two"), seed=2)
        for rows in ((), ((1,),), ((float("nan"), 2),), ((True, 2),), ((float("inf"), 2),)):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                model.score(rows, feature_names=("one", "two"))
        with self.assertRaisesRegex(ValueError, "order"):
            model.score(((1, 2),), feature_names=("two", "one"))

    def test_metrics_orientation_and_rates(self):
        metrics = evaluate_anomaly(labels=("N", "N", "A", "B"), scores=(0.1, 0.6, 0.2, 0.9),
                                   normal_label="N", threshold=0.5)
        self.assertEqual(metrics["confusion_matrix"], [[1, 1], [1, 1]])
        for name in ("precision", "recall", "f1", "fpr", "fnr"):
            self.assertEqual(metrics[name], 0.5)
        self.assertEqual(metrics["roc_auc"], 0.75)
        self.assertAlmostEqual(metrics["average_precision"], 5 / 6)
