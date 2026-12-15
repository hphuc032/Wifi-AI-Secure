"""Pre-load checks using only metadata and existing oracle rows, never fit or predict."""
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

import ai_handoff as adapter
from check_ai_compatibility import read_prefitted_case
from src.api.replay_runtime import ReplayRuntimeConfig
from src.models.xgboost_classifier import XGBoost


@pytest.fixture(autouse=True)
def no_runtime():
    with (
        patch.object(ReplayRuntimeConfig, "load") as load,
        patch("src.models.model_artifact._decode_model") as decode,
        patch.object(XGBoost, "predict_proba") as predict,
    ):
        yield
        load.assert_not_called()
        decode.assert_not_called()
        predict.assert_not_called()


@pytest.fixture(scope="module")
def files():
    with adapter._snapshot(Path(os.environ["APP_AI_ZIP"])) as snapshot, adapter.ZipFile(snapshot) as z:
        return adapter._read_entries(z)[0]


@pytest.fixture
def legacy(files, tmp_path, monkeypatch):
    # Schema-only test envelope. Copy existing values, never derive an oracle from a model.
    root = tmp_path / "xgboost"
    root.mkdir()
    manifest = files["manifest.json"]
    pin = json.loads(manifest)
    probe = json.loads(files["probe.json"])
    (root / "manifest.json").write_bytes(manifest)
    monkeypatch.setenv("WIFI_AI_PREFITTED_FIXTURES", str(tmp_path))
    monkeypatch.setenv("APP_COMPAT_MANIFEST_SHA256", sha256(manifest).hexdigest())
    monkeypatch.setenv("APP_COMPAT_CASE", "reference")
    ref = dict(
        fixture_kind="PREFITTED_SYNTHETIC",
        baseline_versions={"torch": "2.8.0+cpu", "skops": "0.13.0"},
        feature_order=pin["feature_order"], class_order=pin["class_order"],
        artifact_file_sha256=pin["artifact_file_sha256"],
        model_artifact_sha256=pin["model_artifact_sha256"],
        preprocessing_sha256=pin["preprocessing_state_sha256"],
        raw_input=probe["raw_input"], expected_predictions=probe["expected_predictions"],
        expected_probabilities=json.loads(files["references.json"])["probabilities"][:3],
    )

    def read():
        data = json.dumps(ref).encode()
        (root / "reference.json").write_bytes(data)
        monkeypatch.setenv("APP_COMPAT_CASE_SHA256", sha256(data).hexdigest())
        return read_prefitted_case(tmp_path)

    return ref, read


def test_legacy_metadata_only(legacy):
    ref, read = legacy
    assert read()[3] == ref


@pytest.mark.parametrize("versions", [
    None, [], "2.8.0+cpu", {"torch": "2.8.0+cpu"},
    {"torch": "2.8.0", "skops": "0.13.0"},
    {"torch": "2.8.0+cpu", "skops": 13},
    {"torch": "2.8.0+cpu", "skops": "0.13.0", "extra": "1"},
])
def test_reject_baseline(legacy, versions):
    ref, read = legacy
    if versions is None:
        del ref["baseline_versions"]
    else:
        ref["baseline_versions"] = versions
    with pytest.raises(ValueError, match="baseline_versions"):
        read()


@pytest.mark.parametrize("field,value", [
    ("model_version", None), ("model_version", ""), ("model_version", "different"),
    ("model_name", "other"), ("predicted_label", "unknown"),
])
def test_reject_inconsistent_record(legacy, field, value):
    ref, read = legacy
    last = ref["expected_predictions"][-1]
    if value is None:
        del last[field]
    else:
        last[field] = value
    with pytest.raises(ValueError, match="row 2"):
        read()


@pytest.mark.parametrize("field", ["artifact_file_sha256", "model_artifact_sha256", "preprocessing_sha256"])
def test_reject_inconsistent_digest(legacy, field):
    ref, read = legacy
    ref[field] = "0" * 64
    with pytest.raises(ValueError, match=field):
        read()


@pytest.mark.parametrize("version", [None, "wrong"])
def test_zip_last_record(files, version):
    manifest = json.loads(files["manifest.json"])
    records = json.loads(files["references.json"])["records"]
    if version is None:
        del records[-1]["model_version"]
    else:
        records[-1]["model_version"] = version
    with pytest.raises(ValueError, match="model_version mismatch at row 1023"):
        adapter.validate_predictions(records, manifest["model_name"], manifest["model_version"],
                                     manifest["class_order"])


def test_reject_adapter_version_before_archive_access(tmp_path):
    with pytest.raises(ValueError, match="Unsupported handoff adapter format"):
        adapter.receive(tmp_path / "absent.zip", tmp_path, adapter_format="app-xgboost-synthetic-zip/v2")
    assert not list(tmp_path.iterdir())
