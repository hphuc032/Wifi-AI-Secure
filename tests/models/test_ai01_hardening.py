import json
import unittest
from unittest.mock import Mock

import test_ai01
from src.evaluation.evaluate import evaluate
from src.training.train import TrainingConfig, train_and_validate
from src.training.validation import Split, names, validate_split


class HardeningTests(unittest.TestCase):
    fixture = test_ai01.SkeletonTests
    def test_names_require_ordered_sequence(self):
        for value in (None, {"a": 1}, {"a"}, "a", b"a", bytearray(b"a"), (x for x in ("a",))):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "feature_names"):
                names(value, "feature_names")
        with self.assertRaisesRegex(ValueError, "class_order"):
            TrainingConfig(("a",), ("x", "x"), 0)

    def test_feature_containers(self):
        for features in (None, {0: (1, 2)}, [1], [b"ab"], [bytearray(b"ab")],
                         [{1, 2}], [{0: 1, 1: 2}], [(True, 2)]):
            with self.subTest(features=features), self.assertRaisesRegex(ValueError, "features"):
                validate_split(Split(features, ["x"], ("a", "b")), ("a", "b"), ("x", "y"))

    def evaluate(self, **overrides):
        args = dict(truth=["x"], predictions=["x"], class_order=("x", "y"), metadata={})
        return evaluate(**(args | overrides))

    def test_evaluation_containers(self):
        for overrides in ({"truth": None}, {"truth": {"x": 1}}, {"predictions": {"x"}},
                          {"class_order": {"x", "y"}}, {"scores": 1}, {"scores": {0: (1, 2)}},
                          {"scores": [1]}, {"scores": [b"ab"]}, {"scores": [bytearray(b"ab")]},
                          {"scores": [(float("nan"), 1)]}, {"scores": [(1, float("inf"))]}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.evaluate(**overrides)

    def test_strict_metadata(self):
        for metadata in ([], {"bad": object()}, {"bad": [float("nan")]},
                         {"bad": float("inf")}, {"nested": {1: "x"}}):
            with self.subTest(metadata=metadata), self.assertRaisesRegex(ValueError, "metadata"):
                self.evaluate(metadata=metadata)
        metadata = {"nested": {"values": [1, None]}}
        report = self.evaluate(metadata=metadata)
        metadata["nested"]["values"].append(object())
        json.dumps(report, allow_nan=False)

    def run_training(self, factory, **overrides):
        Fixture = self.fixture
        args = dict(config=TrainingConfig(Fixture.features, Fixture.classes, 42),
                    train=Fixture.train, validation=Fixture.validation, mock_factory=factory)
        return train_and_validate(**(args | overrides))

    def test_invalid_splits_do_not_create_or_fit(self):
        Fixture = self.fixture
        for overrides in ({"train": Split(((1, 2),), Fixture.classes[:1], Fixture.features)},
                          {"train": Split(((1, 2),), Fixture.classes[:1], Fixture.features[::-1])},
                          {"validation": Split((b"ab",), Fixture.classes[:1], Fixture.features)}):
            model = Mock()
            factory = Mock(return_value=model)
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.run_training(factory, **overrides)
            factory.assert_not_called()
            model.fit.assert_not_called()

    def test_invalid_mock_predictions(self):
        Fixture = self.fixture
        for output in ([Fixture.classes[0]] * 2, ["unknown"]):
            model = Mock()
            model.predict.return_value = output
            with self.subTest(output=output), self.assertRaises(ValueError):
                self.run_training(lambda: model)

    def test_model_exceptions_propagate(self):
        for method in ("fit", "predict"):
            model = Mock()
            error = RuntimeError(method)
            getattr(model, method).side_effect = error
            with self.subTest(method=method), self.assertRaises(RuntimeError) as raised:
                self.run_training(lambda: model)
            self.assertIs(raised.exception, error)
            if method == "fit":
                model.predict.assert_not_called()

    def test_dynamic_schema_and_missing_validation_classes(self):
        model = Mock()
        model.predict.return_value = ["x"]
        features, classes = ("a", "b", "c"), ("z", "x", "y")
        report = self.run_training(
            lambda: model, config=TrainingConfig(features, classes, 42),
            train=Split(((1, 2, 3),) * 3, classes, features),
            validation=Split(((2, 3, 4),), ["x"], features),
        )
        self.assertEqual(report["class_order"], list(classes))
        self.assertEqual(report["metadata"]["n_features"], 3)
        self.assertEqual(report["metadata"]["n_classes"], 3)
        self.assertEqual(report["metadata"]["validation_missing_classes"], ["z", "y"])
        self.assertIsNone(report["metrics"]["accuracy"])
