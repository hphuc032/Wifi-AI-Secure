import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from src.models.feature_fusion_input import (
    FEATURE_NAMES, predict_fixture_records, read_normalized_mapping, validate_fusion_features,
)
from src.models.feedforward import FeedForward, FeedForwardConfig
from src.models.random_forest import RandomForest
from src.models.xgboost_classifier import XGBoost
from src.training.validation import Split


class FusionInputTests(unittest.TestCase):
    def setUp(self):
        self.labels = tuple(f"synthetic_{i:02d}" for i in range(14))
        self.data = {"mapping_version": "1.0", "feature_names": list(FEATURE_NAMES),
                     "feature_dtype": "float64", "label_field": "axis_16",
                     "label_mapping": dict(enumerate(self.labels)), "normal_label": self.labels[8]}
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.mapping_path = Path(folder.name) / "fixture.json"

    def mapping(self, **changes):
        self.mapping_path.write_text(json.dumps(self.data | changes), encoding="utf-8")
        return read_normalized_mapping(self.mapping_path)

    def test_mapping_round_trip_and_provenance(self):
        mapping = self.mapping()
        self.assertEqual([mapping.encode(mapping.decode(i)) for i in range(14)], list(range(14)))
        self.assertEqual(mapping.provenance()["normal_code"], 8)
        self.assertEqual(len(mapping.mapping_digest), 64)
        for value in (-1, 14, True, "0"):
            with self.assertRaises(ValueError):
                mapping.decode(value)
        with self.assertRaises(ValueError):
            mapping.encode("unknown")

    def test_invalid_mapping(self):
        for changes in ({"mapping_version": "2.0"}, {"feature_names": FEATURE_NAMES[::-1]},
                        {"feature_dtype": "float32"}, {"label_field": "label"},
                        {"normal_label": "unknown"}, {"label_mapping": {0: "only"}},
                        {"label_mapping": dict.fromkeys(range(14), "duplicate")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.mapping(**changes)
        self.mapping_path.write_text('{"mapping_version":"1.0","mapping_version":"1.0"}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            read_normalized_mapping(self.mapping_path)
        self.mapping_path.write_text("{}")
        with self.assertRaisesRegex(ValueError, "fields"):
            read_normalized_mapping(self.mapping_path)

    def test_input_width_order_dtype_and_finite(self):
        self.assertEqual(validate_fusion_features(np.empty((0, 16)), FEATURE_NAMES), ())
        self.assertEqual(len(validate_fusion_features(np.ones((1, 16)), FEATURE_NAMES)), 1)
        for matrix in (np.ones(16), np.ones((2, 15)), np.ones((1, 17)),
                       np.ones((1, 16), dtype=np.float32), np.full((1, 16), np.nan),
                       np.full((1, 16), np.inf)):
            with self.assertRaises(ValueError):
                validate_fusion_features(matrix, FEATURE_NAMES)
        for columns in (FEATURE_NAMES[::-1], FEATURE_NAMES[:-1], FEATURE_NAMES + ("axis_16",),
                        FEATURE_NAMES[:-1] + (FEATURE_NAMES[0],)):
            with self.assertRaises(ValueError):
                validate_fusion_features(np.ones((1, 16)), columns)

    def test_three_classifiers_on_same_synthetic_shape(self):
        mapping = self.mapping()
        order = mapping.canonical_labels[::-1]
        matrix = np.array([np.eye(16)[i] for i in range(14)] * 3, dtype=np.float64)
        rows = validate_fusion_features(matrix, FEATURE_NAMES)
        train = Split(rows[:28], self.labels * 2, FEATURE_NAMES)
        valid = Split(rows[28:], self.labels, FEATURE_NAMES)
        for model in (RandomForest(FEATURE_NAMES, order), XGBoost(FEATURE_NAMES, order),
                      FeedForward(FEATURE_NAMES, order, FeedForwardConfig(epochs=2))):
            with self.subTest(model=type(model).__name__):
                if isinstance(model, FeedForward):
                    model.fit(train, valid, seed=42)
                else:
                    model.fit(train.features, train.labels, seed=42)
                probs = model.predict_proba(valid.features)
                records = predict_fixture_records(
                    predictor=model, mapping=mapping, matrix=matrix[28:], feature_names=FEATURE_NAMES,
                    model_name=type(model).__name__, model_version="synthetic-fixture-v1",
                )
                self.assertEqual(len(records), 14)
                for record, scores in zip(records, probs, strict=True):
                    self.assertEqual(len(scores), 14)
                    self.assertAlmostEqual(sum(scores), 1.0, places=6)
                    self.assertEqual(record["predicted_label"], order[scores.index(max(scores))])
                    self.assertNotIn("confidence", record)
                    self.assertNotIn("anomaly_score", record)
