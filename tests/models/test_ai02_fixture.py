"""AI-02 prototype contract and regression coverage."""
from collections import Counter
from datetime import datetime
import json
import unittest
from unittest.mock import Mock

from fixtures.synthetic import VERSION, build_dataset, check_split_isolation, training_inputs
from src.training.train import train_and_validate
from src.training.validation import Split, validate_split


class SyntheticFixtureTests(unittest.TestCase):
    def test_seed_and_schema_fingerprint(self):
        original = build_dataset(seed=8)
        self.assertEqual(original, build_dataset(seed=8))
        another = build_dataset(seed=9)
        for before, after in zip(original[:3], another[:3]):
            self.assertNotEqual(before, after)
        self.assertEqual(original[-1]["schema_sha256"], another[-1]["schema_sha256"])
        changed = build_dataset(seed=8, n_features=1)
        self.assertNotEqual(original[-1]["schema_sha256"], changed[-1]["schema_sha256"])

    def test_dynamic_schema_distribution_and_ids(self):
        dataset = build_dataset(n_features=2, n_classes=4, train_counts=(8, 2, 1, 1),
                                valid_counts=(1, 0, 1, 0), test_counts=(1, 1, 1, 1))
        metadata = dataset[-1]
        self.assertEqual(metadata["n_features"], 2)
        self.assertEqual(metadata["n_classes"], 4)
        features = tuple(metadata["feature_names"])
        classes = tuple(metadata["class_order"])
        self.assertEqual(features, ("synthetic_feature_0", "synthetic_feature_1"))
        self.assertEqual(classes, tuple(f"synthetic_class_{i}" for i in range(4)))
        self.assertEqual(list(metadata["label_mapping"].items()), list(zip(classes, range(4))))
        for index, (name, counts) in enumerate(zip(
            ("train", "valid", "test"), ((8, 2, 1, 1), (1, 0, 1, 0), (1, 1, 1, 1))
        )):
            x, y = dataset[index], dataset[index + 3]
            split_info = metadata["split_manifest"][name]
            self.assertEqual(len(x), sum(counts))
            self.assertEqual(len(x), len(y))
            self.assertEqual(validate_split(Split(x, y, features), features, classes), (x, y))
            self.assertEqual(tuple(Counter(y)[label] for label in classes), counts)
            self.assertEqual(metadata["class_distribution"][name], dict(zip(classes, counts)))
            self.assertEqual(split_info["n_rows"], len(x))
            self.assertEqual(split_info["seed"], 42 * 3 + index)
            self.assertEqual(split_info["row_ids"],
                             [f"synthetic-42-{name}-{i}" for i in range(len(x))])
        self.assertEqual(metadata, json.loads(json.dumps(metadata, allow_nan=False)))

    def test_isolation_and_deliberate_overlap(self):
        train, valid, test, *_, metadata = build_dataset()
        matrices = dict(train=train, valid=valid, test=test)
        manifest = metadata["split_manifest"]
        check_split_isolation(matrices, manifest)
        with self.assertRaisesRegex(ValueError, "duplicate feature vector"):
            check_split_isolation(matrices | {"test": (train[0], *test[1:])}, manifest)
        manifest["test"]["row_ids"][0] = manifest["train"]["row_ids"][0]
        with self.assertRaisesRegex(ValueError, "overlapping row IDs"):
            check_split_isolation(matrices, manifest)

    def test_invalid_configuration(self):
        for kwargs in ({"seed": True}, {"seed": -1}, {"n_features": 0}, {"n_classes": 1},
                       {"n_classes": 4}, {"train_counts": (1, 0, 1)},
                       {"train_counts": (0, 0, 0)}, {"valid_counts": ()},
                       {"test_counts": (0, 0, 0)}, {"valid_counts": (1, -1, 1)},
                       {"test_counts": (1, True, 1)}, {"train_counts": {1, 2, 3}}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                build_dataset(**kwargs)

    def test_ai01_training_validation_ignore_test(self):
        dataset = build_dataset()
        sentinel = object()
        x_train, x_valid, _, y_train, y_valid, _, metadata = dataset
        config, train, valid = training_inputs(
            (x_train, x_valid, sentinel, y_train, y_valid, sentinel, metadata)
        )
        model = Mock()
        model.predict.return_value = list(y_valid)
        report = train_and_validate(config=config, train=train, validation=valid,
                                    mock_factory=lambda: model)
        model.fit.assert_called_once_with(x_train, y_train, seed=42)
        model.predict.assert_called_once_with(x_valid)
        self.assertEqual(report["sample_count"], len(y_valid))
        self.assertEqual(report["metadata"]["validation_missing_classes"], ["synthetic_class_2"])
        self.assertEqual(report["metadata"]["model_kind"], "mock")
        self.assertEqual(report["metrics_status"], "not_implemented")
        self.assertTrue(all(value is None for value in report["metrics"].values()))
        json.dumps(report, allow_nan=False)

    def test_mock_prediction_and_event_examples(self):
        _, _, _, _, valid_labels, _, metadata = build_dataset()
        predictions = [
            {"predicted_label": label, "model_name": "synthetic_mock", "model_version": VERSION}
            for label in valid_labels
        ]
        events = [
            {**record, "event_id": row_id, "timestamp": "2026-01-01T00:00:00+00:00",
             "source": "synthetic", "alert": False, "details": {"mock": True}}
            for record, row_id in zip(predictions, metadata["split_manifest"]["valid"]["row_ids"],
                                      strict=True)
        ]
        self.assertEqual(len(events), len(valid_labels))
        self.assertEqual(len({event["event_id"] for event in events}), len(events))
        for prediction, event in zip(predictions, events, strict=True):
            self.assertIn(prediction["predicted_label"], metadata["label_mapping"])
            self.assertTrue(all(event[key] == value for key, value in prediction.items()))
            self.assertIsNotNone(datetime.fromisoformat(event["timestamp"]).utcoffset())
            self.assertNotIn("confidence", event)
            self.assertIs(event["alert"], False)
        self.assertEqual(events, json.loads(json.dumps(events, allow_nan=False)))
