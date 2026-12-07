import json
import unittest
from unittest.mock import Mock

from fixtures.synthetic import build_dataset, training_inputs
from src.evaluation.classification import classification_metrics, evaluate_validation
from src.training.random_forest import train_random_forest

SHA = "02194ef0f3ecc64109622a1ccda5312bbc62b7f8"


class ScoreProvenanceTests(unittest.TestCase):
    def run_metrics(self, **changes):
        args = dict(truth=("a", "b"), predictions=("a", "a"), class_order=("a", "b"),
                    metadata={}, scores=((0.8, 0.2), (0.1, 0.9)),
                    score_class_order=("a", "b"))
        return classification_metrics(**(args | changes))

    def test_probability_validation_and_explicit_argmax(self):
        for scores in (((1.2, -0.2), (0.1, 0.9)), ((0.4, 0.3), (0.1, 0.9))):
            with self.subTest(scores=scores), self.assertRaisesRegex(ValueError, "probabilit"):
                self.run_metrics(scores=scores, score_kind="probability")
        with self.assertRaisesRegex(ValueError, "argmax"):
            self.run_metrics(score_kind="probability", prediction_rule="argmax")
        report = self.run_metrics(predictions=("a", "b"), score_kind="probability",
                                  prediction_rule="argmax")
        self.assertEqual(report["score_kind"], "probability")

    def test_non_argmax_policy_and_decision_scores(self):
        report = self.run_metrics(scores=((-3, -5), (-4, 2)), score_kind="decision")
        self.assertEqual(report["score_kind"], "decision")
        self.assertEqual(report["prediction_rule"], "provided")
        self.assertEqual(report["metrics"]["roc_auc"], 1.0)
        self.assertEqual(report["metrics"]["accuracy"], 0.5)
        json.dumps(report, allow_nan=False)
        with self.assertRaisesRegex(ValueError, "scores"):
            self.run_metrics(scores=None, score_class_order=None, score_kind="decision")

    def test_metadata_rejected_before_prediction_and_matches_rf(self):
        config, train, valid = training_inputs(build_dataset())
        model, baseline = train_random_forest(config=config, train=train, validation=valid,
                                              git_sha=SHA)
        metadata = baseline["metadata"]
        for updates in ({"git_sha": "HEAD"}, {"seed": True}, {"dependencies": {}},
                        {"extra": float("nan")}, {"label_mapping": {"synthetic_class_0": False,
                             "synthetic_class_1": 1, "synthetic_class_2": 2}}):
            predictor = Mock()
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                evaluate_validation(model=predictor, validation=valid, metadata=metadata | updates)
            predictor.predict.assert_not_called()
        with self.assertRaisesRegex(ValueError, "seed"):
            evaluate_validation(model=model, validation=valid, metadata=metadata | {"seed": 9})

    def test_training_rejects_unresolved_git_sha_before_fit(self):
        config, train, valid = training_inputs(build_dataset())
        with self.assertRaisesRegex(ValueError, "git_sha"):
            train_random_forest(config=config, train=train, validation=valid, git_sha="HEAD")
