"""Round-trip integration coverage for synthetic replay model artifacts."""
from dataclasses import replace
from hashlib import sha256
from contextlib import ExitStack
import os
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


class ModelArtifactTests(unittest.TestCase):
    def test_rf_artifact_denied_before_read_or_deserialization(self):
        """A valid fitted export does not authorize RF disk loading in any profile."""
        from src.models import model_artifact as loader

        with TemporaryDirectory() as directory:
            artifact, manifest, mapping, state, _, expected = build_fixture(
                Path(directory), "random_forest"
            )
            pin = TrustedModelManifest.read(manifest)
            self.assertEqual(len(expected), 513)  # in-memory RF prediction remains supported
            self.assertEqual(sha256(artifact.read_bytes()).hexdigest(), pin.artifact_file_sha256)
            original_open = Path.open

            def guarded_open(path, *args, **kwargs):
                if path == artifact:
                    self.fail("RF artifact opened before policy check")
                return original_open(path, *args, **kwargs)

            with ExitStack() as stack:
                guards = [stack.enter_context(patch(name, side_effect=AssertionError(name)))
                          for name in ("src.models.model_artifact._decode_model",
                                       "skops.io.load", "skops.io.loads",
                                       "pickle.load", "pickle.loads", "joblib.load")]
                stack.enter_context(patch.object(Path, "open", guarded_open))
                for profile in ("xgboost", "full-regression", "unknown"):
                    with self.subTest(profile=profile), patch.object(loader, "_PROFILE", profile):
                        with self.assertRaisesRegex(BundleVerificationError,
                                                    "RandomForest disk loading blocked"):
                            load_verified_replay_bundle(
                                artifact, manifest_path=manifest,
                                mapping_path=mapping, state_path=state,
                            )
                for guard in guards:
                    guard.assert_not_called()

    def test_feedforward_denied_outside_offline_profile(self):
        from src.models import model_artifact as loader

        with TemporaryDirectory() as directory:
            artifact, manifest, mapping, state, _, _ = build_fixture(Path(directory), "feedforward")
            with patch.object(loader, "_PROFILE", "xgboost"), patch.object(loader, "_decode_model") as decode:
                with self.assertRaisesRegex(BundleVerificationError, "unsupported disk family"):
                    load_verified_replay_bundle(
                        artifact, manifest_path=manifest, mapping_path=mapping, state_path=state,
                    )
                decode.assert_not_called()

    def test_round_trip_all_supported_families(self):
        from src.data.preprocessing import DataPreprocessor

        families = ["xgboost"]
        if os.getenv("WIFI_AI_RUNTIME_PROFILE") == "full-regression":
            families.append("feedforward")
        for family in families:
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
                if family == "xgboost":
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
