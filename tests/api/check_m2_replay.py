"""Synthetic-only integration. No model creation or reference output generation."""
from contextlib import closing
import secrets
import json
import shutil
import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.api.m2_preflight import inspect_files
from src.api.m2_replay import LocalM2Config, canonical_csv
from tests.api.check_m2_preflight import profile


def local(app):
    return TestClient(app, client=("127.0.0.1", 43000))


def upload(client, execution, mode, body, auth, key):
    headers = auth | {"Content-Type": "text/csv", "Idempotency-Key": key,
                      "X-Replay-Manifest": execution.declaration(mode).model_dump_json()}
    return client.post("/experimental/replays", headers=headers, content=body)


def submit(client, auth, key, start, size, expected=200):
    response = client.post(f"/experimental/replays/{key}/batches", headers=auth,
                           json={"start_row": start, "row_count": size})
    assert response.status_code == expected, response.text[:240]
    return response.json()


def test_m2_replay(profile, tmp_path, monkeypatch):
    directory = tmp_path / profile.directory.name
    shutil.copytree(profile.directory, directory)
    token = secrets.token_hex(32)
    auth = {"Authorization": f"Bearer {token}"}
    db = tmp_path / "replay.sqlite"
    config = LocalM2Config(tmp_path, profile.task)
    _, _, ref = inspect_files(profile)

    def app():
        return create_app(db, experimental_replay_runtime=config, experimental_inference_token=token)

    with TestClient(app()) as remote:
        assert remote.get("/health").status_code == 403
    expected_ids = set()
    with local(app()) as client:
        execution = client.app.state.replay_execution
        assert execution is not None
        import src.api.m2_replay as runtime

        original = runtime.transform
        calls = []

        def track(rows, state):
            calls.append(len(rows))
            return original(rows, state)

        monkeypatch.setattr(runtime, "transform", track)
        for mode in ("raw", "prepared"):
            body = canonical_csv(mode, ref[mode])
            key = secrets.token_hex(16)
            assert upload(client, execution, mode, body, {}, key).status_code == 401
            for change in ({"preprocessing_state_sha256": "0" * 64},
                           {"input_source": "production"}, {"model_version": "legacy"}):
                header = execution.declaration(mode).model_dump() | change
                response = client.post("/experimental/replays", content=body, headers=auth | {
                    "Content-Type": "text/csv", "Idempotency-Key": key,
                    "X-Replay-Manifest": json.dumps(header)})
                assert response.status_code == 422
            assert upload(client, execution, mode, body.replace(b"0.0", b"0.00", 1),
                          auth, key).status_code == 422
            assert upload(client, execution, mode, body + body.splitlines(True)[1],
                          auth, key).status_code == 422
            for size in (1, 255, 256, 257):
                key = secrets.token_hex(16)
                payload = canonical_csv(mode, ref[mode][:size])
                for _ in range(2):
                    created = upload(client, execution, mode, payload, auth, key)
                    assert created.status_code == 201, created.text[:240]
                assert created.json()["total_rows"] == size
                calls.clear()
                first = submit(client, auth, key, 0, min(size, 256))
                events = first["events"]
                if size == 257:
                    assert first["committed_rows"] == 256
                    submit(client, auth, key, 0, 257, 422)
                    path = directory / "model.ubj"
                    data = path.read_bytes()
                    path.write_bytes(data + b" ")
                    for start, count in [(0, 256), (256, 1)]:
                        result = submit(client, auth, key, start, count, 409)
                        assert result["detail"]["error_code"] == "BUNDLE_IDENTITY_MISMATCH"
                    path.write_bytes(data)
                    with closing(sqlite3.connect(db)) as conn:
                        conn.execute("""CREATE TRIGGER reject_tail BEFORE INSERT ON replay_event_rows
                            WHEN NEW.row_index=256 BEGIN SELECT RAISE(ABORT,'test'); END""")
                    submit(client, auth, key, 256, 1, 500)
                    with closing(sqlite3.connect(db)) as conn:
                        assert conn.execute("SELECT status, committed_rows FROM replay_runs WHERE replay_id=?",
                                            (key,)).fetchone() == ("PARTIAL", 256)
                        assert conn.execute("SELECT count(*) FROM detection_events").fetchone()[0] == len(expected_ids) + 256
                        conn.execute("DROP TRIGGER reject_tail")
                    events = events + submit(client, auth, key, 256, 1)["events"]
                retry = submit(client, auth, key, 0, min(size, 256))
                assert retry["events"] == first["events"]
                assert retry["status"] == "COMPLETED"
                assert calls == ([] if mode == "prepared" else ([256, 1, 1] if size == 257 else [size]))
                assert [event["predicted_label"] for event in events] == ref["predictions"][:size]
                for i, event in enumerate(events):
                    assert event["event_id"] == f"replay/{key}/{i}"
                    assert event["source"] == f"synthetic_m2_{profile.task}"
                    assert event["model_version"] == "m2-v1"
                    assert event["confidence"] is None and event["details"]["anomaly_score"] is None
                    assert event["alert"] == (event["predicted_label"] != "Normal")
                    if event["alert"]:
                        assert event["details"]["classification"]["severity"] == "MEDIUM"
                    expected_ids.add(event["event_id"])
    with local(app()) as client:
        assert submit(client, auth, key, 256, 1)["events"] == events[-1:]
        with monkeypatch.context() as patch:
            patch.setattr(runtime, "loaded_model_sha256", lambda model: "0" * 64)
            submit(client, auth, key, 256, 1, 409)
        assert client.get("/dashboard/event-summary").json()["total_events"] == len(expected_ids)
    db.unlink()


def test_wrong_runtime_fingerprint_stops_before_prediction(profile, monkeypatch):
    from src.models import verified_replay_bundle
    from src.models.xgboost_classifier import XGBoost

    monkeypatch.setattr(verified_replay_bundle, "loaded_model_sha256", lambda model: "f" * 64)
    monkeypatch.setattr(XGBoost, "predict_proba", lambda *_: pytest.fail("unexpected prediction"))
    with pytest.raises(PermissionError, match="FINGERPRINT_MISMATCH"):
        LocalM2Config(profile.directory.parent, profile.task).load()


def test_failed_parity_disables_replay(profile, tmp_path, monkeypatch):
    from src.models.xgboost_classifier import XGBoost

    monkeypatch.setattr(XGBoost, "predict", lambda _, rows: ["invalid"] * len(rows))
    config = LocalM2Config(profile.directory.parent, profile.task)
    app = create_app(tmp_path / "blocked.db", experimental_replay_runtime=config,
                     experimental_inference_token=secrets.token_hex(32))
    with local(app):
        assert app.state.replay_execution is None
