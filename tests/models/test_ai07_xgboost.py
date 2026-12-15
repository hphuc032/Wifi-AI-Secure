import json
import unittest
from unittest.mock import patch

from sklearn.exceptions import NotFittedError

from fixtures.synthetic import build_dataset, training_inputs
from src.evaluation.classification import evaluate_validation
from src.models.xgboost_classifier import XGBoost, XGBoostConfig
from src.training.train import TrainingConfig
from src.training.validation import Split
from src.training.xgboost_classifier import train_xgboost

SHA = "78e41a20a893c9451edbfd193194b5343962b103"


class XGBoostTests(unittest.TestCase):
    def inputs(self, classes):
        dataset = build_dataset(n_features=classes + 2, n_classes=classes,
                                train_counts=(48, 14, 6)[:classes],
                                valid_counts=(10, 4, 0)[:classes],
                                test_counts=(1,) * classes)
        config, train, valid = training_inputs(
            (*dataset[:2], object(), *dataset[3:5], object(), dataset[-1])
        )
        return TrainingConfig(config.feature_names, config.class_order[::-1], config.seed), train, valid

    def test_binary_multiclass_alignment_and_seed(self):
        for k in (2, 3):
            with self.subTest(classes=k):
                config, train, valid = self.inputs(k)
                source = {label: 20 + i * 4 for i, label in enumerate(config.class_order)}
                with patch.object(XGBoost, "fit", autospec=True, side_effect=XGBoost.fit) as fit:
                    model, report = train_xgboost(
                        config=config, train=train, validation=valid, git_sha=SHA,
                        normal_label="synthetic_class_0", source_label_mapping=source,
                    )
                fit.assert_called_once_with(model, train.features, train.labels, seed=config.seed)
                another = XGBoost(config.feature_names, config.class_order)
                another.fit(train.features, train.labels, seed=config.seed)
                scores = model.predict_proba(valid.features)
                self.assertEqual(scores, another.predict_proba(valid.features))
                self.assertEqual(model.model_label_mapping,
                                 {label: i for i, label in enumerate(config.class_order)})
                for label, row, raw in zip(model.predict(valid.features), scores,
                                           model._model.predict_proba(valid.features), strict=True):
                    self.assertEqual(len(row), k)
                    self.assertAlmostEqual(sum(row), 1, places=6)
                    self.assertEqual(row, tuple(raw))
                    self.assertEqual(label, config.class_order[row.index(max(row))])
                self.assertEqual(report["metadata"]["source_label_mapping"], source)
                self.assertEqual(report["metadata"]["model_name"], "xgboost")
                self.assertEqual(report["metadata"]["model_kind"], "trained")
                self.assertEqual(report["metadata"]["validation_missing_classes"],
                                 ["synthetic_class_2"] if k == 3 else [])
                self.assertEqual(report["sample_count"], len(valid.labels))
                self.assertEqual(report["normal_label"], "synthetic_class_0")
                self.assertEqual(report["score_kind"], "probability")
                self.assertEqual(report["prediction_rule"], "argmax")
                self.assertIsNone(report["metrics"]["artifact_size_bytes"])
                json.dumps(report, allow_nan=False)

    def test_invalid_config_and_fit_inputs(self):
        config, train, valid = self.inputs(3)
        for kwargs in ({"n_estimators": 0}, {"max_depth": True}, {"learning_rate": float("nan")},
                       {"subsample": 2}, {"colsample_bytree": 0}, {"n_jobs": -1},
                       {"reg_alpha": float("inf")}, {"reg_lambda": -1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                XGBoostConfig(**kwargs)
        model = XGBoost(config.feature_names, config.class_order)
        with self.assertRaises(NotFittedError):
            model.predict(valid.features)
        with self.assertRaisesRegex(ValueError, "cover"):
            model.fit(train.features[:1], train.labels[:1], seed=config.seed)
        with self.assertRaisesRegex(ValueError, "class mapping"):
            model.fit(train.features[:1], ("unknown",), seed=config.seed)
        for split in (
            Split(valid.features, valid.labels, valid.feature_names[::-1]),
            Split(((1,),), valid.labels[:1], valid.feature_names),
            *(Split(((bad, 0, 0, 0, 0),), valid.labels[:1], valid.feature_names)
              for bad in ("3", float("nan"), float("inf"))),
        ):
            with self.subTest(split=split), patch.object(XGBoost, "fit") as fit:
                with self.assertRaises(ValueError):
                    train_xgboost(config=config, train=train, validation=split,
                                  git_sha=SHA, normal_label="synthetic_class_0")
                fit.assert_not_called()
        with self.assertRaisesRegex(ValueError, "source_label_mapping"):
            train_xgboost(config=config, train=train, validation=valid, git_sha=SHA,
                          normal_label="synthetic_class_0", source_label_mapping={"wrong": 1})

    def test_prediction_shape_ties_and_provenance(self):
        config, train, valid = self.inputs(2)
        model, report = train_xgboost(config=config, train=train, validation=valid,
                                      git_sha=SHA, normal_label="synthetic_class_0")
        for rows in ((), ((1,),), ((float("nan"), 0, 0, 0),)):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                model.predict_proba(rows)
        with patch.object(model, "predict_proba", return_value=((0.5, 0.5),)):
            self.assertEqual(model.predict(valid.features[:1]), config.class_order[:1])
        for field, value in (("seed", 2), ("model_name", "random_forest"),
                             ("config", {}), ("model_label_mapping", {})):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                evaluate_validation(model=model, validation=valid,
                                    metadata=report["metadata"] | {field: value})

    def test_provenance_required_and_boolean_config_rejected(self):
        from unittest.mock import Mock

        for field in XGBoostConfig.__dataclass_fields__:
            with self.subTest(field=field), self.assertRaises(ValueError):
                XGBoostConfig(**{field: True})
        config, train, valid = self.inputs(2)
        model, report = train_xgboost(config=config, train=train, validation=valid,
                                      git_sha=SHA, normal_label="synthetic_class_0")
        impostor = Mock()
        with self.assertRaisesRegex(ValueError, "EvaluationProvenance"):
            evaluate_validation(model=impostor, validation=valid, metadata=report["metadata"])
        impostor.predict.assert_not_called()
        for updates, message in (({"model_kind": "mock"}, "EvaluationProvenance"),
                                 ({"source_label_mapping": {
                                     label: False for label in config.class_order
                                 }}, "source_label_mapping")):
            with self.subTest(updates=updates), self.assertRaisesRegex(ValueError, message):
                evaluate_validation(model=model, validation=valid,
                                    metadata=report["metadata"] | updates)
