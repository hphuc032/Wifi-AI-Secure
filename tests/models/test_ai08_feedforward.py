import json
import unittest
from unittest.mock import patch

import torch
from sklearn.exceptions import NotFittedError
from torch import nn

from fixtures.synthetic import build_dataset, training_inputs
from src.evaluation.classification import evaluate_validation
from src.models.feedforward import FeedForward, FeedForwardConfig
from src.training.feedforward import train_feedforward
from src.training.train import TrainingConfig
from src.training.validation import Split

SHA = "d3451048bc81cb0a7e22e375a4611b3544af8a39"


class FeedForwardTests(unittest.TestCase):
    def inputs(self, k):
        dataset = build_dataset(n_features=k + 1, n_classes=k, train_counts=(3, 2, 2)[:k],
                                valid_counts=(3, 2, 0)[:k], test_counts=(1,) * k)
        config, train, valid = training_inputs(
            (*dataset[:2], object(), *dataset[3:5], object(), dataset[-1])
        )
        return TrainingConfig(config.feature_names, config.class_order[::-1], config.seed), train, valid

    def test_reproducible_logits_canonical_scores_and_balanced_small_batches(self):
        for k in (2, 3):
            with self.subTest(classes=k):
                config, train, valid = self.inputs(k)
                cfg = FeedForwardConfig(hidden_layers=(8, 4), epochs=4, batch_size=2,
                                        class_weight="balanced")
                with patch.object(FeedForward, "fit", autospec=True, side_effect=FeedForward.fit) as fit:
                    model, report = train_feedforward(
                        config=config, train=train, validation=valid, git_sha=SHA,
                        normal_label="synthetic_class_0", network_config=cfg,
                    )
                fit.assert_called_once_with(model, train, valid, seed=config.seed)
                other = FeedForward(config.feature_names, config.class_order, cfg)
                other.fit(train, valid, seed=config.seed)
                logits = model.predict_logits(valid.features)
                self.assertEqual(tuple(logits.shape), (len(valid.labels), k))
                self.assertFalse(logits.requires_grad)
                self.assertTrue(torch.equal(logits, other.predict_logits(valid.features)))
                self.assertEqual(model.predict_proba(valid.features), tuple(
                    tuple(row) for row in logits.softmax(dim=1).tolist()
                ))
                for label, scores in zip(model.predict(valid.features),
                                         model.predict_proba(valid.features), strict=True):
                    self.assertAlmostEqual(sum(scores), 1, places=6)
                    self.assertEqual(label, config.class_order[scores.index(max(scores))])
                self.assertTrue(any(isinstance(layer, nn.BatchNorm1d) for layer in model._model))
                self.assertFalse(any(module.training for module in model._model.modules()))
                self.assertEqual(report["metadata"]["class_order"], list(config.class_order))
                self.assertEqual(report["metadata"]["model_kind"], "trained")
                self.assertEqual(report["metadata"]["data_source"], "synthetic")
                for i, label in enumerate(config.class_order):
                    self.assertAlmostEqual(model.training_summary["class_weights"][i],
                                           len(train.labels) / (k * train.labels.count(label)))
                self.assertEqual(report["metadata"]["validation_missing_classes"],
                                 ["synthetic_class_2"] if k == 3 else [])
                json.dumps(report, allow_nan=False)
                with self.assertRaisesRegex(ValueError, "seed"):
                    evaluate_validation(model=model, validation=valid,
                                        metadata=report["metadata"] | {"seed": 1})

    def test_validation_does_not_change_state_and_best_checkpoint_is_restored(self):
        config, train, valid = self.inputs(2)
        model = FeedForward(config.feature_names, config.class_order,
                            FeedForwardConfig(epochs=10, patience=2))
        snapshots = []
        real_metrics = FeedForward._validation_metrics

        def observe(network, x, y):
            before = {name: tensor.clone() for name, tensor in network.state_dict().items()}
            calls = []
            hook = network.register_forward_pre_hook(
                lambda module, _: calls.append((module.training, torch.is_grad_enabled()))
            )
            try:
                real_metrics(network, x, y)
            finally:
                hook.remove()
            self.assertEqual(calls, [(False, False)])
            self.assertFalse(network.training)
            self.assertTrue(all(torch.equal(before[key], val)
                                for key, val in network.state_dict().items()))
            snapshots.append(before)
            return ((0.5, 0.1), (0.7, 0.4), (0.7, 0.3),
                    (0.7, 0.3), (0.6, 0.05))[len(snapshots) - 1]

        with patch.object(model, "_validation_metrics", side_effect=observe):
            model.fit(train, valid, seed=config.seed)
        self.assertEqual(model.training_summary["best_epoch"], 3)
        self.assertEqual(model.training_summary["epochs_run"], 5)
        self.assertEqual(model.training_summary["best_validation_macro_f1"], 0.7)
        self.assertEqual(model.training_summary["best_validation_loss"], 0.3)
        self.assertTrue(model.training_summary["early_stopped"])
        final = model._model.state_dict()
        self.assertTrue(all(torch.equal(final[key], val) for key, val in snapshots[2].items()))
        self.assertTrue(any(not torch.equal(final[key], val) for key, val in snapshots[-1].items()))

    def test_validation_before_fit_and_bad_features(self):
        config, train, valid = self.inputs(2)
        model = FeedForward(config.feature_names, config.class_order)
        with self.assertRaises(NotFittedError):
            model.predict(valid.features)
        for kwargs in ({"batch_size": 1}, {"dropout": True}, {"hidden_layers": (True,)},
                       {"learning_rate": float("nan")}, {"threads": 8}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                FeedForwardConfig(**kwargs)
        for bad in (float("nan"), float("inf"), "1", 1e100):
            rows = ((bad, 0, 0),)
            with self.subTest(bad=bad), patch.object(model, "_network") as create:
                with self.assertRaises(ValueError):
                    model.fit(train, Split(rows, valid.labels[:1], valid.feature_names), seed=42)
                create.assert_not_called()
        with self.assertRaisesRegex(ValueError, "order"):
            model.fit(train, Split(valid.features, valid.labels, valid.feature_names[::-1]), seed=42)
        with self.assertRaisesRegex(ValueError, "cover"):
            model.fit(Split(train.features[:1], train.labels[:1], train.feature_names), valid, seed=42)
        with self.assertRaisesRegex(ValueError, "class mapping"):
            model.fit(train, Split(valid.features, ("unknown",) * len(valid.labels),
                                   valid.feature_names), seed=42)
        model.fit(train, valid, seed=42)
        with self.assertRaises(ValueError):
            model.predict(((1,),))
