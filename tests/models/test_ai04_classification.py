import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from fixtures.synthetic import build_dataset, training_inputs
from src.evaluation.classification import classification_metrics, evaluate_validation
from src.training.random_forest import train_random_forest


class ClassificationTests(unittest.TestCase):
    def test_hand_calculated_metrics(self):
        result = classification_metrics(
            truth=("normal", "normal", "attack"), predictions=("normal", "attack", "attack"),
            class_order=("normal", "attack", "absent"), metadata={}, normal_label="normal",
            scores=((.9, .1, 0), (.4, .6, 0), (.1, .9, 0)),
            score_class_order=("normal", "attack", "absent"),
        )
        m = result["metrics"]
        self.assertEqual(m["confusion_matrix"], [[1, 1, 0], [0, 1, 0], [0, 0, 0]])
        self.assertEqual(m["row_normalized_confusion_matrix"], [[.5, .5, 0], [0, 1, 0],
                                                               [None, None, None]])
        self.assertAlmostEqual(m["accuracy"], 2 / 3)
        self.assertAlmostEqual(m["macro_precision"], .5)
        self.assertAlmostEqual(m["macro_recall"], .5)
        self.assertAlmostEqual(m["macro_f1"], 4 / 9)
        self.assertAlmostEqual(m["weighted_f1"], 2 / 3)
        self.assertEqual(m["fpr"], .5)
        self.assertEqual(m["auc_eligible_classes"], ["normal", "attack"])
        self.assertEqual(m["roc_auc"], 1)
        self.assertEqual(m["average_precision"], 1)
        self.assertEqual(m["per_class"]["absent"]["undefined"], ["precision", "recall", "f1"])
        json.dumps(result, allow_nan=False)

    def test_missing_normal_and_invalid_scores(self):
        args = dict(truth=("attack",), predictions=("attack",), class_order=("normal", "attack"),
                    metadata={}, normal_label="normal")
        result = classification_metrics(**args)
        self.assertIsNone(result["metrics"]["fpr"])
        self.assertIn("no actual Normal", result["unavailable_reasons"]["fpr"])
        unconfigured = classification_metrics(**(args | {"normal_label": None}))
        self.assertIn("not configured", unconfigured["unavailable_reasons"]["fpr"])
        self.assertIsNone(result["metrics"]["roc_auc"])
        unavailable = classification_metrics(**args, scores=((.1, .9),),
                                             score_class_order=args["class_order"])
        self.assertIsNone(unavailable["metrics"]["average_precision"])
        for scores, order in ((("attack",), args["class_order"]),
                              (((float("inf"), 0),), args["class_order"]),
                              (((0, 1),), ("attack", "normal")),
                              (((0, 1), (1, 0)), args["class_order"])):
            with self.subTest(scores=scores, order=order), self.assertRaises(ValueError):
                classification_metrics(**args, scores=scores, score_class_order=order)

    def test_rf_validation_only_and_artifact_measurement(self):
        dataset = build_dataset(train_counts=(60, 24, 12), valid_counts=(12, 8, 0))
        config, train, valid = training_inputs((*dataset[:2], object(), *dataset[3:5],
                                               object(), dataset[-1]))
        model, baseline = train_random_forest(config=config, train=train, validation=valid,
                                              git_sha="02194ef0f3ecc64109622a1ccda5312bbc62b7f8")
        predict = Mock(wraps=model.predict)
        score = Mock(wraps=model.predict_proba)
        with TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "test.bin"
            artifact.write_bytes(b"abc")
            report = evaluate_validation(
                model=Mock(predict=predict), validation=valid,
                metadata=baseline["metadata"] | {"model_kind": "mock"},
                normal_label="synthetic_class_0", score_predictor=score,
                score_class_order=config.class_order, artifact=artifact,
            )
        predict.assert_called_once_with(valid.features)
        score.assert_called_once_with(valid.features)
        self.assertEqual(report["metrics"]["artifact_size_bytes"], 3)
        self.assertGreaterEqual(report["metrics"]["inference_latency_ms"], 0)
        self.assertEqual(report["sample_count"], 20)
        self.assertEqual(report["metadata"]["split"], "validation")
        json.dumps(report, allow_nan=False)
