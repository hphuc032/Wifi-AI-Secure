"""AI-01 private synthetic inputs and mock model."""
import json
import random
import unittest

from src.evaluation.evaluate import evaluate
from src.training.train import TrainingConfig, train_and_validate
from src.training.validation import Split, validate_split


class MockClassifier:
    def __init__(self):
        self.calls = []

    def fit(self, features, labels, *, seed):
        self.calls.append(("fit", features, labels, seed))
        self.label = random.Random(seed).choice(labels)

    def predict(self, features):
        self.calls.append(("predict", features))
        return [self.label] * len(features)


class SkeletonTests(unittest.TestCase):
    features = ("synthetic_a", "synthetic_b")
    classes = ("synthetic_normal", "synthetic_other")
    train = Split(((1, 2), (3, 4)), classes, features)
    validation = Split(((7, 8),), classes[:1], features)

    def test_smoke_and_reproducibility(self):
        runs = []
        for _ in range(2):
            model = MockClassifier()
            report = train_and_validate(
                config=TrainingConfig(self.features, self.classes, 42),
                train=self.train, validation=self.validation, mock_factory=lambda: model,
            )
            self.assertEqual(model.calls, [
                ("fit", self.train.features, self.classes, 42),
                ("predict", self.validation.features),
            ])
            self.assertEqual(report["metadata"]["data_source"], "synthetic")
            self.assertEqual(report["metadata"]["model_kind"], "mock")
            self.assertIsNone(report["metrics"]["macro_f1"])
            runs.append((report, model.label))
            json.dumps(report, allow_nan=False)
        self.assertEqual(*runs)

    def test_invalid_splits(self):
        for split in (
            Split(((1, 2),), self.classes, self.features),
            Split(((1, 2),), self.classes[:1], self.features[:1]),
            Split(((1, 2),), self.classes[:1], (*self.features, "extra")),
            Split(((1, 2),), self.classes[:1], self.features[:1] * 2),
            Split(((1, 2),), self.classes[:1], self.features[::-1]),
            Split(((1,),), self.classes[:1], self.features),
            Split((("1", 2),), self.classes[:1], self.features),
            Split(((float("nan"), 2),), self.classes[:1], self.features),
            Split(((float("inf"), 2),), self.classes[:1], self.features),
            Split(((1, 2),), ("unknown",), self.features),
            Split((), (), self.features),
        ):
            with self.subTest(split=split), self.assertRaises(ValueError):
                validate_split(split, self.features, self.classes)

    def test_invalid_configuration(self):
        for args in (((), self.classes, 0), (self.features, self.classes[:1], 0),
                     (self.features, self.classes, -1), (self.features, self.classes, True)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                TrainingConfig(*args)

    def test_invalid_validation_prevents_model_creation(self):
        with self.assertRaises(ValueError):
            train_and_validate(
                config=TrainingConfig(self.features, self.classes, 42), train=self.train,
                validation=Split((), (), self.features),
                mock_factory=lambda: self.fail("invalid input reached model creation"),
            )

    def test_no_test_argument(self):
        with self.assertRaisesRegex(TypeError, "test"):
            train_and_validate(
                config=TrainingConfig(self.features, self.classes, 42), train=self.train,
                validation=self.validation, test=self.train, mock_factory=MockClassifier,
            )

    def test_evaluation_input(self):
        args = dict(truth=self.classes, class_order=self.classes, metadata={})
        report = evaluate(**args, predictions=self.classes, scores=((0, 1), (1, 0)))
        self.assertTrue(report["scores_supplied"])
        self.assertEqual(report["metrics_status"], "not_implemented")
        for predictions, scores in ((self.classes[:1], None), (("bad", "bad"), None),
                                     (self.classes, ((0, 1),)), (self.classes, ((1,), (1,))),
                                     (self.classes, ((0, 1), (float("inf"), 0)))):
            with self.subTest(predictions=predictions, scores=scores), self.assertRaises(ValueError):
                evaluate(**args, predictions=predictions, scores=scores)
