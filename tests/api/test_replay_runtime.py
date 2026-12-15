"""Disposable AI exports exercised through the real APP lifespan, HTTP and SQLite."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import runpy
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient

from src.alerts.rules import AlertPolicy
from src.api.main import create_app
from src.api.replay_runtime import ReplayRuntimeConfig

TOKEN = "synthetic-replay-runtime-token-" + "x" * 16
AUTH = {"Authorization": "Bearer " + TOKEN}
ROOT = "/experimental/replays"
KEY = "a" * 32
RUN = f"{ROOT}/{KEY}"


@pytest.fixture
def runtime(tmp_path):
    build = runpy.run_path(str(Path(__file__).parents[1] / "models/fixtures/app12_model_artifact.py"))
    artifact, manifest, mapping, state, raw, expected = build["build_fixture"](tmp_path)
    data = json.loads(manifest.read_text())
    policy = AlertPolicy(
        model_name=data["model_name"], model_version=data["model_version"],
        known_labels=data["class_order"], label_rules=(), anomaly_rule=None,
        confidence_calibrated=False,
    )
    return ReplayRuntimeConfig(artifact, manifest, mapping, state, policy), raw, expected


def application(path, config):
    return create_app(path / "events.db", experimental_replay_runtime=config,
                      experimental_inference_token=TOKEN)


def upload(client, rows, mode="raw", **changes):
    bundle = client.app.state.replay_execution.bundle
    names = [column["name"] for column in bundle.metadata["features"]]
    declaration = dict(
        bundle.identity.app_provenance(), input_source="synthetic", input_mode=mode,
        feature_columns=[dict(name=name, dtype="float64") for name in names],
        training_source_declared="synthetic",
    )
    declaration.update(changes)
    lines = [",".join(names)] + [",".join(map(str, row)) for row in rows]
    return client.post(ROOT, content=("\n".join(lines) + "\n").encode(), headers=AUTH | {
        "Content-Type": "text/csv", "Idempotency-Key": KEY,
        "X-Replay-Manifest": json.dumps(declaration),
    })


def batch(client, start=0, count=1):
    return client.post(RUN + "/batches", headers=AUTH,
                       json={"start_row": start, "row_count": count})


def mismatch(response):
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["error_code"] == "BUNDLE_IDENTITY_MISMATCH"


@pytest.mark.parametrize("mode", ["raw", "prepared"])
@pytest.mark.parametrize("count", [1, 256])
def test_runtime_parity_and_retry(tmp_path, runtime, mode, count, monkeypatch):
    from src.data.preprocessing import DataPreprocessor

    config, raw, expected = runtime
    with TestClient(application(tmp_path, config)) as client:
        bundle = client.app.state.replay_execution.bundle
        rows = raw[:count]
        if mode == "prepared":
            names = tuple(item["name"] for item in bundle.metadata["features"])
            rows = bundle.transform_raw(rows, feature_names=names).matrix
        calls = []
        transform = DataPreprocessor.transform

        def track(*args, **kwargs):
            calls.append(1)
            return transform(*args, **kwargs)

        monkeypatch.setattr(DataPreprocessor, "transform", track)
        assert upload(client, rows, mode, preprocessing_state_sha256="0" * 64).status_code == 422
        created = upload(client, rows, mode)
        assert created.status_code == 201, created.text
        assert "bundle_identity" not in created.json()["provenance"]
        stored = client.app.state.replay_repository.get_replay(KEY)
        assert stored["provenance"]["bundle_identity"] == asdict(bundle.identity)
        result = batch(client, count=count)
        assert result.status_code == 200, result.text
        events = result.json()["events"]
        assert [e["predicted_label"] for e in events] == [e["predicted_label"] for e in expected[:count]]
        assert batch(client, count=count).json()["events"] == events
        assert len(calls) == (mode == "raw")
        assert client.get("/dashboard/event-summary").json()["total_events"] == count
        assert not {"torch", "skops"}.intersection(sys.modules)


@pytest.mark.parametrize("field", ["artifact_path", "manifest_path", "mapping_path", "state_path"])
def test_bad_startup_disables_only_replay(tmp_path, runtime, field):
    config, _, _ = runtime
    getattr(config, field).write_bytes(b"invalid")
    with TestClient(application(tmp_path, config)) as client:
        assert client.app.state.replay_execution is None
        response = client.post(ROOT, headers=AUTH | {
            "Content-Type": "text/csv", "Idempotency-Key": KEY, "X-Replay-Manifest": "{}",
        }, content=b"invalid")
        assert response.status_code == 503
        assert client.get("/events").json() == []


def test_weight_swap_rollback_and_restore(tmp_path, runtime, monkeypatch):
    from src.models.xgboost_classifier import XGBoost

    config, raw, _ = runtime
    other = tmp_path / "other"
    other.mkdir()
    fit = XGBoost.fit
    with monkeypatch.context() as patch:
        patch.setattr(XGBoost, "fit", lambda self, features, labels, seed:
                      fit(self, features, labels[::-1], seed=seed))
        build = runpy.run_path(str(Path(__file__).parents[1] / "models/fixtures/app12_model_artifact.py"))
        replacement = ReplayRuntimeConfig(*build["build_fixture"](other)[:4], config.policy).load()

    with TestClient(application(tmp_path, config)) as client:
        state = client.app.state
        original = state.replay_execution
        a, b = map(lambda x: asdict(x.bundle.identity), (original, replacement))
        assert a.pop("model_artifact_sha256") != b.pop("model_artifact_sha256")
        assert a == b
        assert upload(client, raw[:3]).status_code == 201
        # Replace the global runtime on a different thread after DATA transform.
        # The in-flight adapter must still invoke the original verified bundle.
        bundle_type = type(original.bundle)
        transform = bundle_type.transform_raw
        predict = bundle_type.predict
        invoked = []

        def swap_after_transform(bundle, *args, **kwargs):
            result = transform(bundle, *args, **kwargs)
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(setattr, state, "replay_execution", replacement).result(timeout=5)
            return result

        def track_prediction(bundle, rows):
            invoked.append(bundle)
            return predict(bundle, rows)

        with monkeypatch.context() as patch:
            patch.setattr(bundle_type, "transform_raw", swap_after_transform)
            patch.setattr(bundle_type, "predict", track_prediction)
            first = batch(client).json()["events"]
        assert invoked == [original.bundle]
        assert state.replay_execution is replacement
        mismatch(batch(client, 1, 2))
        assert client.get("/events").json() == first
        state.replay_execution = original
        with closing(sqlite3.connect(tmp_path / "events.db")) as db, db:
            db.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON replay_event_rows
                          WHEN NEW.row_index=2 BEGIN SELECT RAISE(ABORT,'stop'); END""")
        assert batch(client, 1, 2).status_code == 500
        assert client.get(RUN, headers=AUTH).json()["status"] == "PARTIAL"
        with closing(sqlite3.connect(tmp_path / "events.db")) as db, db:
            db.execute("DROP TRIGGER interrupt")
            assert db.execute("SELECT count(*) FROM replay_event_rows").fetchone() == (1,)
        state.replay_execution = replacement
        with monkeypatch.context() as patch:
            def forbidden(*args, **kwargs):
                pytest.fail("mismatch reached transform or prediction")

            patch.setattr(type(original.bundle), "transform_raw", forbidden)
            patch.setattr(type(original.bundle), "predict", forbidden)
            mismatch(batch(client))
            mismatch(batch(client, 1, 2))
        assert client.get("/events").json() == first
        assert client.get(RUN, headers=AUTH).json()["committed_rows"] == 1
        state.replay_execution = original
        assert batch(client, 1, 2).json()["status"] == "COMPLETED"
        state.replay_execution = replacement
        mismatch(batch(client))
        state.replay_execution = original
        assert batch(client).json()["events"] == first
        assert len(client.get("/events").json()) == 3
    assert state.replay_execution is None
    # Windows rejects deletion if a SQLite handle survives lifespan shutdown.
    (tmp_path / "events.db").unlink()


@pytest.mark.parametrize("field", ["mapping_path", "state_path"])
def test_identity_change_before_batch_and_on_guard_exit(tmp_path, runtime, field, monkeypatch):
    config, raw, _ = runtime
    path = getattr(config, field)
    original = path.read_bytes()
    with TestClient(application(tmp_path, config)) as client:
        assert upload(client, raw[:2]).status_code == 201
        path.write_bytes(original + b" ")
        mismatch(batch(client))
        path.write_bytes(original)
        execution = client.app.state.replay_execution
        prepare = execution.inference.prepare_replay_events

        def change_after_prediction(*args, **kwargs):
            events = prepare(*args, **kwargs)
            path.write_bytes(original + b" ")
            return events

        with monkeypatch.context() as patch:
            patch.setattr(execution.inference, "prepare_replay_events", change_after_prediction)
            mismatch(batch(client))
        assert client.get("/events").json() == []
        assert client.get(RUN, headers=AUTH).json()["committed_rows"] == 0
        path.write_bytes(original)
        assert batch(client).status_code == 200


def test_prepared_order_and_incomplete_stored_pin(tmp_path, runtime):
    config, raw, _ = runtime
    with TestClient(application(tmp_path, config)) as client:
        columns = [dict(name=f"feature_{i:02d}", dtype="float64") for i in reversed(range(16))]
        assert upload(client, raw[:1], "prepared", feature_columns=columns).status_code == 422
        assert upload(client, raw[:1], "prepared").status_code == 201
        with closing(sqlite3.connect(tmp_path / "events.db")) as db, db:
            provenance = json.loads(db.execute("SELECT provenance_json FROM replay_runs").fetchone()[0])
            del provenance["bundle_identity"]["execution_mode"]
            db.execute("UPDATE replay_runs SET provenance_json=?", (json.dumps(provenance),))
        mismatch(batch(client))
        assert client.get("/events").json() == []
    (tmp_path / "events.db").unlink()
