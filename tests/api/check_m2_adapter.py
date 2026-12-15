"""External M2 inventory required. Only server-owned pins authorize native loading."""
from contextlib import closing
from dataclasses import replace
import secrets
import sqlite3

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api import m2_adapter as adapter
from src.api.main import create_app
from tests.api.check_m2_preflight import profile


@pytest.mark.parametrize("mode", ["raw", "prepared"])
def test_batches(profile, monkeypatch, mode):
    manifest, _, ref = adapter.inspect_files(profile)
    names = tuple(manifest["raw_order" if mode == "raw" else "feature_order"])
    calls = []
    transform = adapter.transform

    def measured(rows, state):
        calls.append(len(rows))
        return transform(rows, state)

    monkeypatch.setattr(adapter, "transform", measured)
    batches = list(adapter.offline_batches(profile, mode, names))
    assert [len(part) for part in batches] == [256, 1]
    assert calls == ([256, 1] if mode == "raw" else [])
    np.testing.assert_array_equal(np.vstack(batches), ref["prepared"])
    for invalid in (names[::-1], names[:-1], names + names[:1]):
        with pytest.raises(ValueError, match="feature order"):
            list(adapter.offline_batches(profile, mode, invalid))


@pytest.mark.parametrize("change", ["label", "class_order", "shape", "delta", "version", "count"])
def test_comparator_rejects_corrupted_copy_of_oracle(profile, change):
    manifest, _, ref = adapter.inspect_files(profile)
    rows = [adapter.M2Prediction(profile.task, manifest["model_name"], manifest["model_version"],
                                 tuple(manifest["class_order"]), label, tuple(vector))
            for label, vector in zip(ref["predictions"], ref["probabilities"], strict=True)]
    last = rows.pop()
    edits = {
        "label": {"label": ""},
        "class_order": {"class_order": last.class_order[::-1]},
        "shape": {"probabilities": last.probabilities[:-1]},
        "delta": {"probabilities": (last.probabilities[0] + 2e-7,) + last.probabilities[1:]},
        "version": {"model_version": "unknown"},
    }
    if change != "count":
        rows.append(replace(last, **edits[change]))
    with pytest.raises(ValueError, match="prediction|probability"):
        adapter.check_outputs(profile, tuple(rows))


def test_identity(profile):
    manifest, _, _ = adapter.inspect_files(profile)
    expected = manifest["model_artifact_sha256"]
    with pytest.raises(PermissionError, match="UNVERIFIED"):
        adapter.compare_identity(expected, "", "FINGERPRINT")
    with pytest.raises(PermissionError, match="FINGERPRINT_MISMATCH"):
        adapter.compare_identity(expected, manifest["artifact_file_sha256"], "FINGERPRINT")
    with pytest.raises(PermissionError, match="MANIFEST_MISMATCH"):
        adapter.compare_identity(profile.observed_manifest_sha256, expected, "MANIFEST")


def test_disabled_restart_and_retry(profile, tmp_path, monkeypatch):
    monkeypatch.setattr(adapter, "OWNER_PINS", {})
    config = adapter.M2RuntimeConfig(profile.directory.parent, profile.task)
    monkeypatch.setattr(adapter, "inspect_snapshot", lambda *_: pytest.fail("read before trust"))
    with pytest.raises(PermissionError, match="M2_ARTIFACT_UNVERIFIED"):
        config.load()
    db = tmp_path / "offline.sqlite"
    token = secrets.token_hex(32)
    headers = {"Content-Type": "text/csv", "Idempotency-Key": secrets.token_hex(16),
               "X-Replay-Manifest": "{}"}
    for _ in range(2):
        app = create_app(db, experimental_replay_runtime=config, experimental_inference_token=token)
        with TestClient(app) as client:
            assert app.state.replay_execution is None
            url = "/experimental/replays"
            assert client.post(url, headers=headers, content=b"x").status_code == 401
            auth = headers | {"Authorization": f"Bearer {token}"}
            for _ in range(2):
                response = client.post(url, headers=auth, content=b"x")
                assert response.status_code == 503
                assert response.json() == {"detail": "Experimental replay runtime unavailable"}
            assert client.get("/dashboard/event-summary").json()["total_events"] == 0
        with closing(sqlite3.connect(db)) as connection:
            assert connection.execute("SELECT COUNT(*) FROM detection_events").fetchone() == (0,)
            assert connection.execute("SELECT COUNT(*) FROM replay_runs").fetchone() == (0,)
    db.unlink()


def test_owner_pinned_native_parity(profile):
    result = adapter.M2RuntimeConfig(profile.directory.parent, profile.task).qualify()
    assert set(result) == {f"{mode}/{n}" for mode in ("raw", "prepared") for n in (1, 255, 256, 257)}
    assert max(result.values()) <= 1e-7
    print(profile.task, result)


@pytest.mark.parametrize("field,value", [
    ("source", "AWID3"), ("evaluation", "EXPLORATORY"),
    ("capture_independent", False), ("approval_sha256", "a" * 64),
])
def test_future_real_context_never_inherits_synthetic_approval(profile, field, value):
    manifest, state, _ = adapter.inspect_files(profile)
    manifest["context"][field] = value
    with pytest.raises(ValueError, match="unsupported provenance"):
        adapter.validate_metadata(profile.task, manifest, state)


def test_consistent_but_unknown_mapping(profile):
    manifest, state, _ = adapter.inspect_files(profile)
    for mapping in (manifest["mapping"], state["spec"]["hashes"]):
        mapping["LABEL_POLICY_V1"] = "f" * 64
    with pytest.raises(ValueError, match="identity"):
        adapter.validate_metadata(profile.task, manifest, state)


def test_wrong_external_pin_stops_before_deserialization(profile, monkeypatch):
    monkeypatch.setattr(adapter, "OWNER_PINS", {profile.task: "0" * 64})
    config = adapter.M2RuntimeConfig(profile.directory.parent, profile.task)
    with pytest.raises(ValueError, match="manifest digest"):
        config.qualify()


def test_modified_manifest(profile, tmp_path):
    from dataclasses import replace

    (tmp_path / "manifest.json").write_bytes((profile.directory / "manifest.json").read_bytes() + b" ")
    with pytest.raises(ValueError, match="manifest digest"):
        adapter.inspect_snapshot(replace(profile, directory=tmp_path))
