import unittest

from sklearn.exceptions import NotFittedError

from fixtures.synthetic import build_dataset, training_inputs
from src.models.random_forest import RandomForest, RandomForestConfig
from src.training.random_forest import train_random_forest
from src.training.validation import Split

SHA = "48edc0e2ec277f888fe24511805badc6ac135c34"


class RandomForestTests(unittest.TestCase):
    def setUp(self):
        dataset = build_dataset(n_features=5, n_classes=3, train_counts=(60, 24, 12),
                                valid_counts=(12, 8, 0))
        # Force a different canonical order from sklearn's sorted class order.
        dataset[-1]["class_order"].reverse()
        self.config, self.train, self.valid = training_inputs(
            (*dataset[:2], object(), *dataset[3:5], object(), dataset[-1])
        )

    def run_forest(self):
        return train_random_forest(config=self.config, train=self.train, validation=self.valid,
                                   git_sha=SHA, forest_config=RandomForestConfig(
                                       class_weight="balanced"))

    def test_real_model_and_alignment_are_reproducible(self):
        model, report = self.run_forest()
        other, _ = self.run_forest()
        scores = model.predict_proba(self.valid.features)
        labels = model.predict(self.valid.features)
        self.assertEqual(scores, other.predict_proba(self.valid.features))
        self.assertEqual(len(labels), len(scores))
        self.assertEqual(len(labels), len(self.valid.labels))
        self.assertEqual(report["metadata"]["model_kind"], "trained")
        self.assertEqual(report["metadata"]["data_source"], "synthetic")
        self.assertEqual(report["metadata"]["validation_missing_classes"], ["synthetic_class_2"])
        sklearn_rows = model._model.predict_proba(self.valid.features)
        indices = [list(model._model.classes_).index(c) for c in self.config.class_order]
        for row, raw, label in zip(scores, sklearn_rows, labels, strict=True):
            self.assertAlmostEqual(sum(row), 1)
            self.assertEqual(row, tuple(raw[i] for i in indices))
            self.assertEqual(label, self.config.class_order[row.index(max(row))])

    def test_invalid_inputs(self):
        model = RandomForest(self.config.feature_names, self.config.class_order)
        with self.assertRaises(NotFittedError):
            model.predict(self.valid.features)
        for kwargs in ({"n_estimators": True}, {"max_depth": 0}, {"n_jobs": -1},
                       {"class_weight": "invalid"}, {"min_samples_leaf": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                RandomForestConfig(**kwargs)
        for split in (
            Split(self.valid.features, self.valid.labels, self.valid.feature_names[::-1]),
            Split(((1,),), self.valid.labels[:1], self.valid.feature_names),
            Split(((1, 1, 1, 1, float("nan")),), self.valid.labels[:1], self.valid.feature_names),
            Split(((1, 1, 1, 1, float("inf")),), self.valid.labels[:1], self.valid.feature_names),
            Split(((1, 1, 1, 1, "1"),), self.valid.labels[:1], self.valid.feature_names),
            Split(self.valid.features[:1], ("unknown",), self.valid.feature_names),
        ):
            with self.subTest(split=split), self.assertRaises(ValueError):
                train_random_forest(config=self.config, train=self.train, validation=split,
                                    git_sha=SHA)
