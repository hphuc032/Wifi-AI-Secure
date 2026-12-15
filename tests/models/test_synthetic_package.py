"""Synthetic-only packaging against the integrated experimental DATA/AI runtime."""
import json
from importlib.util import find_spec
from dataclasses import replace
from hashlib import sha256
from unittest.mock import patch

import numpy as np
import pytest

from src.models.model_artifact import load_verified_replay_bundle
from src.models.verified_replay_bundle import BundleVerificationError
from src.training import synthetic_package as pkg


pytestmark = pytest.mark.skipif(find_spec("src.data") is None, reason="requires integrated DATA modules")


@pytest.fixture(scope="module")
def candidate(tmp_path_factory):
    root = tmp_path_factory.mktemp("package") / "candidate"
    report = pkg.run_synthetic(root, seed=42, git_sha="a" * 40, export_family="xgboost")
    return root, report


def load(root, manifest=None, artifact=None):
    return load_verified_replay_bundle(
        artifact or root / "xgboost.model", manifest_path=manifest or root / "manifest.json",
        mapping_path=root / "mapping.json", state_path=root / "state.json",
    )


def test_repeatable_disjoint_streams():
    a, b = pkg.synthetic_inputs(42)
    c, d = pkg.synthetic_inputs(42)
    np.testing.assert_array_equal(a[0], c[0])
    np.testing.assert_array_equal(b[0], d[0])
    assert a[1] == c[1] and b[1] == d[1]
    assert not set(map(tuple, a[0])).intersection(map(tuple, b[0]))
    assert not np.array_equal(pkg.synthetic_inputs(43)[0][0], a[0])


def test_train_only_state(candidate):
    root, report = candidate
    meta = report["metadata"]
    state = json.loads((root / "state.json").read_bytes())
    assert state["fit_metadata"]["fit_scope"] == meta["fit_scope"] == "EXPERIMENTAL"
    assert state["fit_metadata"]["training_sample_count"] == meta["train_rows"] == 336
    raw = pkg.synthetic_inputs(42)[0][0]
    from src.data.feature_mapping import FeatureMapping
    from src.data.preprocessing import DataPreprocessor, PreprocessingConfig

    mapping = FeatureMapping.load(root / "mapping.json")
    check = DataPreprocessor(mapping.to_schema(), PreprocessingConfig(scaling="min_max"))
    check.fit(raw, feature_names=pkg.FEATURE_NAMES, fit_scope="EXPERIMENTAL")
    assert json.loads(json.dumps(check.to_dict(), allow_nan=False)) == state
    assert meta["validation_rows"] == 140 and meta["selected_model"] is None
    assert meta["package"]["chunk_rows"] == [256, 256, 1]
    assert not set(meta["train_ids"]).intersection(meta["validation_ids"])
    assert report["models"]["isolation_forest"]["fit_rows"] == 24
    selection = report["binary_detection"]["isolation_forest"]["threshold_selection"]
    assert selection["normal_support"] == 10 and selection["comparison"] == ">"
    assert set(report["multiclass_classification"]) == {"random_forest", "xgboost", "feedforward"}


def test_public_bundle(candidate):
    root, report = candidate
    bundle = load(root)
    info = report["metadata"]["package"]
    assert info["manifest_sha256"] == sha256((root / "manifest.json").read_bytes()).hexdigest()
    assert info["model_artifact_sha256"] == bundle.identity.model_artifact_sha256
    assert info["artifact_file_sha256"] == sha256((root / "xgboost.model").read_bytes()).hexdigest()
    probe = json.loads((root / "probe.json").read_bytes())
    raw = np.asarray(probe["raw_input"], dtype=np.float64)
    from src.data.preprocessing import DataPreprocessor

    with patch.object(DataPreprocessor, "fit", side_effect=AssertionError("refit")):
        assert bundle.predict_raw(raw, feature_names=pkg.FEATURE_NAMES) == probe["expected_predictions"]
        with pytest.raises(ValueError):
            bundle.transform_raw(raw, feature_names=pkg.FEATURE_NAMES[::-1])
        with pytest.raises(BundleVerificationError):
            bundle.verify_identity(replace(bundle.identity, model_artifact_sha256="0" * 64))


@pytest.mark.parametrize("key", [
    "class_order", "feature_order", "execution_mode", "model_artifact_sha256",
    "feature_mapping_sha256", "preprocessing_state_sha256", "training_source",
])
def test_manifest_rejection(candidate, tmp_path, key):
    root, _ = candidate
    obj = json.loads((root / "manifest.json").read_bytes())
    obj[key] = obj[key][::-1] if key.endswith("order") else "0" * 64
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(obj))
    with pytest.raises((BundleVerificationError, ValueError)):
        load(root, manifest=manifest)


def test_reject_before_decode(candidate, tmp_path):
    root, _ = candidate
    corrupt = tmp_path / "xgboost.model"
    corrupt.write_bytes((root / corrupt.name).read_bytes() + b"x")
    with patch("src.models.model_artifact._decode_model", side_effect=AssertionError("decoded")):
        with pytest.raises(BundleVerificationError, match="checksum"):
            load(root, artifact=corrupt)


@pytest.mark.parametrize("family", ["random_forest", "isolation_forest", "feedforward"])
def test_restricted_family(tmp_path, monkeypatch, family):
    monkeypatch.setenv("WIFI_AI_RUNTIME_PROFILE", "xgboost")
    with pytest.raises(ValueError):
        pkg.run_synthetic(tmp_path / "run", seed=42, git_sha="a"*40, export_family=family)
    assert not (tmp_path / "run").exists()
