"""Round-trip integration coverage for synthetic replay model artifacts."""
from dataclasses import replace
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from fixtures.app12_model_artifact import build_fixture
from src.models.feature_fusion_input import FEATURE_NAMES
from src.models.model_artifact import TrustedModelManifest, load_verified_replay_bundle
from src.models.verified_replay_bundle import BundleVerificationError


@unittest.skipUnless(find_spec("src.data"), "requires the combined DATA–AI snapshot")
class ModelArtifactTests(unittest.TestCase):
    def test_feedforward_uses_cpu_weights_only(self):
        import torch

        with TemporaryDirectory() as directory:
            artifact, manifest, mapping, state, raw, expected = build_fixture(
                Path(directory), "feedforward"
            )
            with (patch.object(torch, "load", wraps=torch.load) as read,
                  patch.object(torch.jit, "script", side_effect=AssertionError("JIT")),
                  patch.object(torch.jit, "load", side_effect=AssertionError("TorchScript")),
                  patch.object(torch.export, "load", side_effect=AssertionError("PT2")),
                  patch.object(torch._inductor, "aoti_load_package", side_effect=AssertionError("AOT"))):
                bundle = load_verified_replay_bundle(
                    artifact, manifest_path=manifest, mapping_path=mapping, state_path=state,
                )
                read.assert_called_once()
                self.assertIs(read.call_args.kwargs["weights_only"], True)
                self.assertEqual(read.call_args.kwargs["map_location"], "cpu")
                pin = TrustedModelManifest.read(manifest).identity
                with bundle.verified_batch(pin):
                    self.assertEqual(bundle.predict_raw(raw, feature_names=FEATURE_NAMES), expected)

    def test_disk_family_policy(self):
        import skops.io

        with TemporaryDirectory() as directory:
            artifact, manifest, mapping, state, *_ = build_fixture(Path(directory), "random_forest")
            def load():
                return load_verified_replay_bundle(
                    artifact, manifest_path=manifest, mapping_path=mapping, state_path=state,
                )

            with patch.object(skops.io, "loads") as decode:
                with self.assertRaisesRegex(BundleVerificationError, "disk loading blocked"):
                    load()
                decode.assert_not_called()
            values = json.loads(manifest.read_bytes())
            values.update(model_family="unknown", model_name="unknown")
            manifest.write_text(json.dumps(values))
            with patch("src.models.model_artifact._decode_model") as decode:
                with self.assertRaisesRegex(BundleVerificationError, "unsupported"):
                    load()
                decode.assert_not_called()

    def test_round_trip_all_supported_families(self):
        from src.data.preprocessing import DataPreprocessor

        for family in ("random_forest", "xgboost", "feedforward"):
            with self.subTest(family=family), TemporaryDirectory() as directory:
                artifact, manifest_path, mapping, state, raw, expected = build_fixture(
                    Path(directory), family
                )
                manifest = TrustedModelManifest.read(manifest_path)

                def load():
                    return load_verified_replay_bundle(
                        artifact, manifest_path=manifest_path, mapping_path=mapping, state_path=state,
                    )

                with (patch.object(DataPreprocessor, "fit", side_effect=AssertionError("fit")),
                      patch.object(DataPreprocessor, "fit_transform", side_effect=AssertionError("refit"))):
                    bundle = load()
                    self.assertEqual(bundle.verify_identity(manifest.identity), manifest.identity)
                    self.assertEqual(tuple(bundle.preprocessing_metadata["feature_names"]), FEATURE_NAMES)
                    original_transform = DataPreprocessor.transform
                    with patch.object(DataPreprocessor, "transform", autospec=True,
                                      side_effect=original_transform) as transform:
                        prepared = bundle.transform_raw(raw, feature_names=FEATURE_NAMES)
                        transform.assert_called_once()
                        transform.reset_mock()
                        self.assertEqual(bundle.predict_transformed(prepared), expected)
                        transform.assert_not_called()
                        self.assertEqual(bundle.predict_raw(raw, feature_names=FEATURE_NAMES), expected)
                        transform.assert_called_once()
                        transform.reset_mock()
                        chunks = [item for start in range(0, len(raw), 256)
                                  for item in bundle.predict_raw(raw[start:start + 256],
                                                                 feature_names=FEATURE_NAMES)]
                        self.assertEqual(chunks, expected)
                        self.assertEqual(transform.call_count, 3)
                    with self.assertRaises(ValueError):
                        bundle.predict_transformed(replace(prepared, feature_names=FEATURE_NAMES[::-1]))
                    with self.assertRaises(ValueError):
                        bundle.predict_raw(raw.astype(np.float32), feature_names=FEATURE_NAMES)

                original = artifact.read_bytes()
                artifact.write_bytes(original + b"changed")
                with patch("src.models.model_artifact._decode_model") as decode:
                    with self.assertRaisesRegex(BundleVerificationError, "file checksum"):
                        load()
                    decode.assert_not_called()
                artifact.write_bytes(original)

                values = json.loads(manifest_path.read_bytes())
                for field in ("feature_mapping_sha256", "preprocessing_state_sha256"):
                    manifest_path.write_text(json.dumps(values | {field: "0" * 64}))
                    with self.assertRaisesRegex(ValueError, "checksum"):
                        load()
                for field in ("feature_order", "class_order"):
                    manifest_path.write_text(json.dumps(values | {field: values[field][::-1]}))
                    with self.assertRaisesRegex(BundleVerificationError, "order"):
                        load()
                manifest_path.write_text(json.dumps(values | {"model_artifact_sha256": "0" * 64}))
                with self.assertRaisesRegex(BundleVerificationError, "fingerprint"):
                    load()

                # Re-export changed fitted weights while retaining the original trusted pin.
                from src.models.model_artifact import _decode_model, save_model_artifact

                changed = _decode_model(original, manifest)
                if family == "random_forest":
                    changed._model.estimators_[0].tree_.value.flat[0] += 1
                elif family == "xgboost":
                    changed._model.get_booster().set_param(
                        {"base_score": json.dumps([0.4] * len(manifest.class_order))}
                    )
                else:
                    next(changed._model.parameters()).detach().view(-1)[0] += 1
                replacement = artifact.with_name("replacement.model")
                digest = save_model_artifact(replacement, changed)
                artifact.write_bytes(replacement.read_bytes())
                self.assertEqual(digest, sha256(artifact.read_bytes()).hexdigest())
                manifest_path.write_text(json.dumps(values | {"artifact_file_sha256": digest}))
                with self.assertRaisesRegex(BundleVerificationError, "fingerprint"):
                    load()
                self.assertEqual(bundle.predict_transformed(prepared), expected)
