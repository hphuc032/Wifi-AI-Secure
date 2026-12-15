"""Explicit pytest target for a trusted, prefitted synthetic handoff (no fit)."""
from contextlib import closing
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from unittest.mock import patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ai_handoff import validate_predictions
from src.alerts.rules import AlertPolicy
from src.api.replay_runtime import ReplayRuntimeConfig
from src.data.preprocessing import DataPreprocessor
from src.models.feature_fusion_input import FEATURE_NAMES
from src.models.model_artifact import TrustedModelManifest
from src.models.xgboost_classifier import XGBoost
from test_replay_runtime import AUTH, KEY, ROOT, RUN, application, batch, mismatch, upload


def read_prefitted_case(tmp_path):
    root = Path(os.environ["WIFI_AI_PREFITTED_FIXTURES"]) / "xgboost"
    kind = os.environ.get("APP_COMPAT_CASE", "reference")
    if kind not in ("probe", "reference"):
        raise ValueError("Unsupported prefitted case")

    def pinned(name, variable):
        data = (root / name).read_bytes()
        assert sha256(data).hexdigest() == os.environ[variable]
        return data

    manifest = tmp_path / "manifest.json"
    manifest.write_bytes(pinned("manifest.json", "APP_COMPAT_MANIFEST_SHA256"))
    pin = TrustedModelManifest.read(manifest)
    assert pin.model_family == "xgboost" and pin.feature_order == tuple(FEATURE_NAMES)
    assert len(pin.class_order) == 14
    ref = json.loads(pinned(f"{kind}.json", "APP_COMPAT_CASE_SHA256"))
    assert ref["feature_order"] == list(pin.feature_order)
    if kind == "reference":
        # Source environment in tests/models/check_xgboost_runtime.py, not this venv.
        if ref.get("baseline_versions") != {"torch": "2.8.0+cpu", "skops": "0.13.0"}:
            raise ValueError("Invalid baseline_versions")
        assert ref["fixture_kind"] == "PREFITTED_SYNTHETIC"
        assert ref["class_order"] == list(pin.class_order)
        for field, digest in (
            ("artifact_file_sha256", pin.artifact_file_sha256),
            ("model_artifact_sha256", pin.identity.model_artifact_sha256),
            ("preprocessing_sha256", pin.identity.preprocessing_state_sha256),
        ):
            if ref.get(field) != digest:
                raise ValueError(f"Reference mismatch: {field}")
        assert len(ref["expected_probabilities"]) == len(ref["raw_input"])
    else:
        assert (ref["source"], ref["execution_mode"]) == ("SYNTHETIC", "EXPERIMENTAL")
    assert len(ref["raw_input"]) == len(ref["expected_predictions"]) >= 2
    validate_predictions(ref["expected_predictions"], pin.identity.model_name,
                         pin.identity.model_version, pin.class_order)
    return root, manifest, pin, ref, kind


@pytest.fixture
def handoff(tmp_path):
    root, manifest, pin, ref, kind = read_prefitted_case(tmp_path)
    policy = AlertPolicy(
        model_name=pin.identity.model_name, model_version=pin.identity.model_version,
        known_labels=pin.class_order, label_rules=(), anomaly_rule=None,
        confidence_calibrated=False,
    )
    config = ReplayRuntimeConfig(root / pin.artifact_file, manifest, root / "mapping.json",
                                 root / "state.json", policy)
    with (
        patch.object(XGBoost, "fit", side_effect=AssertionError("fit")),
        patch.object(DataPreprocessor, "fit", side_effect=AssertionError("refit")),
        patch.object(DataPreprocessor, "fit_transform", side_effect=AssertionError("refit")),
    ):
        yield config, pin, ref, kind


def check_vectors(vectors, expected, order, predictions):
    scores = np.asarray(vectors)
    assert scores.shape == (len(predictions), len(order))
    assert np.isfinite(scores).all() and ((0 <= scores) & (scores <= 1)).all()
    np.testing.assert_allclose(scores.sum(axis=1), 1, atol=1e-6, rtol=0)
    assert [order[i] for i in scores.argmax(axis=1)] == [
        item["predicted_label"] for item in predictions
    ]
    assert np.shape(expected) == scores.shape
    np.testing.assert_allclose(scores, expected, atol=1e-6, rtol=0, equal_nan=False)


def test_vector_comparison_rejects_column_swap_with_same_winner():
    order = ("c", "b", "a")
    prediction = [{"predicted_label": "b"}]
    actual = [[0.1, 0.7, 0.2]]
    check_vectors(actual, actual, order, prediction)
    with pytest.raises(AssertionError):
        check_vectors(actual, [[0.2, 0.7, 0.1]], order, prediction)


def test_corrupt_export_never_enables_replay(handoff, tmp_path):
    config, _, ref, _ = handoff
    # Control: a missing dependency or broken original must not count as rejection.
    with TestClient(application(tmp_path / "control", config)) as control:
        response = upload(control, ref["raw_input"][:1])
        assert response.status_code == 201
        request = response.request
    damaged = tmp_path / config.artifact_path.name
    damaged.write_bytes(config.artifact_path.read_bytes() + b"!")
    with TestClient(application(tmp_path, replace(config, artifact_path=damaged))) as client:
        assert client.app.state.replay_execution is None
        assert client.post(ROOT, headers=request.headers, content=request.content).status_code == 503
        assert client.get("/events").json() == []


def test_replay_vectors_and_pinned_retry(handoff, tmp_path, monkeypatch):
    verify_replay(handoff, tmp_path, monkeypatch)


def verify_replay(handoff, tmp_path, monkeypatch):
    config, pin, ref, kind = handoff
    raw = np.asarray(ref["raw_input"], dtype=np.float64)
    assert raw.shape == (len(raw), 16) and np.isfinite(raw).all()
    fixture_bundle = config.load().bundle
    if kind == "reference":
        assert json.loads(json.dumps(fixture_bundle.preprocessing_metadata)) == ref["preprocessing_metadata"]
    if kind == "zip":
        prepared = ref["prepared"]
    else:
        prepared = fixture_bundle.transform_raw(raw, feature_names=pin.feature_order).matrix
    transform, predict = DataPreprocessor.transform, XGBoost.predict_proba
    transforms, vectors = [], []

    def track_transform(self, *args, **kwargs):
        result = transform(self, *args, **kwargs)
        if kind == "zip":
            start = len(transforms) * 256
            np.testing.assert_array_equal(result.matrix, prepared[start:start + 256])
        transforms.append(1)
        return result

    def track_scores(self, features):
        assert tuple(self.class_order) == pin.class_order
        scores = predict(self, features)
        vectors.extend(scores)
        return scores

    monkeypatch.setattr(DataPreprocessor, "transform", track_transform)
    monkeypatch.setattr(XGBoost, "predict_proba", track_scores)
    raw_vectors = None
    for mode, rows in (("raw", raw), ("prepared", prepared)):
        directory = tmp_path / mode
        directory.mkdir()
        transforms.clear()
        vectors.clear()
        with TestClient(application(directory, config)) as client:
            state = client.app.state
            bundle = state.replay_execution.bundle
            assert bundle.verify_identity(pin.identity) == pin.identity
            assert set(bundle.metadata["canonical_labels"]) == set(pin.class_order)
            assert bundle.metadata["confidence_calibrated"] is False
            assert upload(client, rows, mode).status_code == 201
            stored = state.replay_repository.get_replay(KEY)["provenance"]
            assert stored["bundle_identity"] == asdict(pin.identity)
            events = []
            for start in range(0, len(rows), 256):
                count = min(256, len(rows) - start)
                result = batch(client, start, count)
                assert result.status_code == 200
                chunk = result.json()["events"]
                assert len(chunk) == count
                events.extend(chunk)
                assert batch(client, start, count).json()["events"] == chunk
                assert len(vectors) == len(events)
                assert len(transforms) == (start // 256 + 1 if mode == "raw" else 0)
            assert client.get("/dashboard/event-summary").json()["total_events"] == len(rows)
            for i, (event, prediction) in enumerate(zip(events, ref["expected_predictions"], strict=True)):
                assert event["predicted_label"] == prediction["predicted_label"]
                assert (event["model_name"], event["model_version"]) == (
                    pin.identity.model_name, pin.identity.model_version
                )
                assert prediction.items() <= event.items()
                assert event["source"] == "synthetic"
                assert event["confidence"] is None
                assert event["details"]["replay"] == dict(
                    replay_id=KEY, row_index=i, input_mode=mode, execution_mode="EXPERIMENTAL"
                )
            if mode == "raw":
                raw_vectors = tuple(vectors)
            if kind in ("reference", "zip"):
                print(mode, len(rows), "max delta",
                      np.max(np.abs(np.asarray(vectors) - ref["expected_probabilities"])))
                check_vectors(vectors, ref["expected_probabilities"], pin.class_order,
                              ref["expected_predictions"])
            if mode == "prepared":
                check_vectors(vectors, raw_vectors, pin.class_order, ref["expected_predictions"])


def test_reject_drift_after_prefix(handoff, tmp_path, monkeypatch):
    config, pin, ref, _ = handoff
    with TestClient(application(tmp_path, config)) as client:
        rows = ref["raw_input"][:2]
        for field in ("feature_schema_version", "model_artifact_sha256"):
            bad = "wrong" if field == "feature_schema_version" else "0" * 64
            assert upload(client, rows, **{field: bad}).status_code == 422
        assert upload(client, rows).status_code == 201
        prefix = batch(client).json()["events"]
        assert len(prefix) == 1
        with closing(sqlite3.connect(tmp_path / "events.db")) as db:
            original = db.execute("SELECT provenance_json FROM replay_runs").fetchone()[0]
            data = json.loads(original)
            assert data["bundle_identity"] == asdict(pin.identity)
            with monkeypatch.context() as guard:
                def forbidden(*args, **kwargs):
                    pytest.fail("identity mismatch reached transform or prediction")

                guard.setattr(DataPreprocessor, "transform", forbidden)
                guard.setattr(XGBoost, "predict_proba", forbidden)
                for field in ("model_artifact_sha256", "feature_schema_version"):
                    data["bundle_identity"] = dict(asdict(pin.identity), **{field: "0" * 64})
                    with db:
                        db.execute("UPDATE replay_runs SET provenance_json=?", (json.dumps(data),))
                    mismatch(batch(client))
                    mismatch(batch(client, 1))
                    assert client.get(RUN, headers=AUTH).json()["committed_rows"] == 1
                    assert client.get("/events").json() == prefix
                    assert db.execute("SELECT row_index FROM replay_event_rows").fetchall() == [(0,)]
            with db:
                db.execute("UPDATE replay_runs SET provenance_json=?", (original,))
        assert batch(client).json()["events"] == prefix
        assert batch(client, 1).json()["status"] == "COMPLETED"
        assert len(client.get("/events").json()) == 2
