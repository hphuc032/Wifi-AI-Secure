"""Run separately with unittest discovery in a clean XGBoost-only process."""
from dataclasses import replace
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


class ImportGuard:
    def __init__(self):
        self.attempts = []

    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"skops", "torch"}:
            self.attempts.append(fullname)
            raise AssertionError(fullname)


def setUpModule():
    global guard, np, loader, XGBoost, DataPreprocessor, build_fixture
    for package in ("torch", "skops"):
        if package in sys.modules or find_spec(package) is not None:
            raise AssertionError(f"{package} must be absent")
    guard = ImportGuard()
    sys.meta_path.insert(0, guard)
    unittest.addModuleCleanup(sys.meta_path.remove, guard)
    import numpy as np
    from src.models import model_artifact as loader
    from src.models.xgboost_classifier import XGBoost
    from src.data.preprocessing import DataPreprocessor
    from fixtures.app12_model_artifact import build_fixture


class RuntimeChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.files = build_fixture(Path(scratch.name), "xgboost")

    def tearDown(self):
        self.assertEqual(guard.attempts, [])
        self.assertFalse({"torch", "skops"} & sys.modules.keys())

    def load(self):
        artifact, manifest, mapping, state, *_ = self.files
        return loader.load_verified_replay_bundle(
            artifact, manifest_path=manifest, mapping_path=mapping, state_path=state)

    def test_cross_version(self):
        root = Path(os.environ["WIFI_AI_PREFITTED_FIXTURES"]) / "xgboost"
        ref = json.loads((root / "reference.json").read_bytes())
        self.assertEqual(ref["fixture_kind"], "PREFITTED_SYNTHETIC")
        self.assertEqual(ref["baseline_versions"], {"torch": "2.8.0+cpu", "skops": "0.13.0"})
        pin = loader.TrustedModelManifest.read(root / "manifest.json")
        self.assertEqual(pin.artifact_file_sha256, ref["artifact_file_sha256"])
        self.assertEqual(pin.identity.model_artifact_sha256, ref["model_artifact_sha256"])
        self.assertEqual(list(pin.class_order), ref["class_order"])
        self.assertEqual(list(pin.feature_order), ref["feature_order"])
        with (patch.object(XGBoost, "fit", side_effect=AssertionError("fit")),
              patch.object(DataPreprocessor, "fit", side_effect=AssertionError("fit")),
              patch.object(DataPreprocessor, "fit_transform", side_effect=AssertionError("refit"))):
            bundle = loader.load_verified_replay_bundle(
                root / pin.artifact_file, manifest_path=root / "manifest.json",
                mapping_path=root / "mapping.json", state_path=root / "state.json")
            self.assertEqual(json.loads(json.dumps(bundle.preprocessing_metadata)),
                             ref["preprocessing_metadata"])
            for n in (0, 1, 16, 255, 256, 257, 513, 1024):
                with self.subTest(rows=n), bundle.verified_batch(pin.identity):
                    raw = np.asarray((ref["raw_input"] * 2)[:n]).reshape(n, 16)
                    expected = (ref["expected_predictions"] * 2)[:n]
                    names = pin.feature_order
                    self.assertEqual(bundle.predict_raw(raw, feature_names=names), expected)
                    chunks = [raw[i:i+256] for i in range(0, n, 256)]
                    self.assertEqual([row for x in chunks for row in
                                      bundle.predict_raw(x, feature_names=names)], expected)
                    if n:
                        # Test-only access to probabilities on the actual bound adapter.
                        def scores(x):
                            result = bundle.transform_raw(x, feature_names=names)
                            return bundle._predictor._model.predict_proba(result.matrix)
                        full = scores(raw)
                        np.testing.assert_allclose(full, (ref["expected_probabilities"] * 2)[:n],
                                                   atol=1e-6, rtol=0)
                        np.testing.assert_allclose(np.concatenate([scores(x) for x in chunks]),
                                                   full, atol=1e-6, rtol=0)

    def test_transform_and_pin(self):
        _, manifest, _, _, raw, expected = self.files
        names = loader.TrustedModelManifest.read(manifest).feature_order
        bundle = self.load()
        with patch.object(DataPreprocessor, "transform", autospec=True,
                          side_effect=DataPreprocessor.transform) as transform:
            prepared = bundle.transform_raw(raw, feature_names=names)
            transform.assert_called_once()
            transform.reset_mock()
            self.assertEqual(bundle.predict_transformed(prepared), expected)
            transform.assert_not_called()
            self.assertEqual(bundle.predict_raw(raw, feature_names=names), expected)
            transform.assert_called_once()
        with patch.object(XGBoost, "predict") as predict:
            with self.assertRaises(loader.BundleVerificationError):
                with bundle.verified_batch(replace(bundle.identity, model_version="other")):
                    bundle.predict_raw(raw, feature_names=names)
            predict.assert_not_called()

    def test_denied_families(self):
        path = self.files[1]
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        for family in ("random_forest", "feedforward", "unknown"):
            with self.subTest(family=family), patch.object(loader, "_decode_model") as decode:
                values = json.loads(original)
                values.update(model_family=family, model_name=family)
                path.write_text(json.dumps(values))
                with self.assertRaises(loader.BundleVerificationError):
                    self.load()
                decode.assert_not_called()

    def test_reject_real_synthetic_exports_before_decode(self):
        for family in ("random_forest", "feedforward"):
            root = Path(os.environ["WIFI_AI_PREFITTED_FIXTURES"]) / family
            manifest = root / "manifest.json"
            pin = loader.TrustedModelManifest.read(manifest)
            artifact = root / pin.artifact_file
            self.assertEqual(sha256(artifact.read_bytes()).hexdigest(), pin.artifact_file_sha256)
            with self.subTest(family=family), patch.object(loader, "_decode_model") as decode:
                with self.assertRaisesRegex(loader.BundleVerificationError, "blocked|unsupported"):
                    loader.load_verified_replay_bundle(
                        artifact, manifest_path=manifest, mapping_path=root / "mapping.json",
                        state_path=root / "state.json")
                decode.assert_not_called()

    def test_identity_and_order(self):
        path = self.files[1]
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        for key in ("feature_order", "class_order", "feature_mapping_sha256",
                    "preprocessing_state_sha256", "model_artifact_sha256"):
            with self.subTest(field=key):
                values = json.loads(original)
                values[key] = values[key][::-1] if key.endswith("order") else "0" * 64
                path.write_text(json.dumps(values))
                with self.assertRaises(ValueError):
                    self.load()

    def test_tampering_and_format(self):
        artifact, manifest, *_ = self.files
        original = artifact.read_bytes()
        self.addCleanup(artifact.write_bytes, original)
        self.addCleanup(manifest.write_bytes, manifest.read_bytes())
        artifact.write_bytes(original + b"x")
        with patch.object(loader, "_decode_model") as decode:
            with self.assertRaisesRegex(ValueError, "checksum"):
                self.load()
            decode.assert_not_called()
        magic, header, payload = original.split(b"\n", 2)
        for field in ("family", "seed", "format"):
            with self.subTest(field=field):
                meta = json.loads(header)
                if field == "family":
                    meta["family"] = "feedforward"
                elif field == "seed":
                    meta["provenance"]["seed"] = -1
                content = b"\n".join((magic, json.dumps(meta).encode(),
                                       b"{}" if field == "format" else payload))
                artifact.write_bytes(content)
                values = json.loads(manifest.read_bytes())
                values["artifact_file_sha256"] = sha256(content).hexdigest()
                manifest.write_text(json.dumps(values))
                with patch("xgboost.XGBClassifier.load_model") as native:
                    with self.assertRaises(loader.BundleVerificationError):
                        self.load()
                    native.assert_not_called()
