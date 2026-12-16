"""No external artifacts, inference or reference uploads in these tests."""
from contextlib import closing
from dataclasses import replace
import secrets
import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.api import awid3_adapter as adapter
from src.api import awid3_replay
from src.api.awid3_replay import AWID3Execution, LocalAWID3Config, create_local_app, database_for
from src.api.m2_replay import M2Execution, LocalM2Config


@pytest.mark.parametrize("field", ["missing", "scope", "decision", "manifest"])
def test_missing_or_wrong_approval(field, tmp_path, monkeypatch):
    approvals = {} if field == "missing" else {
        "binary": replace(adapter.APPROVALS["binary"], **{field: "0" * 64})}
    monkeypatch.setattr(adapter, "APPROVALS", approvals)
    monkeypatch.setattr(adapter, "inspect_snapshot", lambda *_: pytest.fail("unexpected access"))
    with pytest.raises(PermissionError):
        adapter.AWID3Verifier(tmp_path, "binary").qualify()
    with pytest.raises(PermissionError):
        LocalAWID3Config(tmp_path, "binary").load()


@pytest.mark.parametrize("task", ["binary", "multiclass"])
def test_replay_denied_before_files_and_on_restart(task, tmp_path, monkeypatch):
    monkeypatch.setattr(awid3_replay, "_REFERENCE_GRANTS", {})
    monkeypatch.setattr(adapter, "inspect_snapshot", lambda *_: pytest.fail("unexpected access"))
    token = secrets.token_hex(32)
    config = LocalAWID3Config(tmp_path, task)
    with pytest.raises(PermissionError, match="REFERENCE_REPLAY_NOT_AUTHORIZED"):
        config.load()
    with pytest.raises(ValueError):
        M2Execution(config)
    with pytest.raises(ValueError):
        AWID3Execution(LocalM2Config(tmp_path, task))
    for _ in range(2):
        app = create_local_app(tmp_path, tmp_path, task, token)
        with TestClient(app, client=("127.0.0.1", 43001)) as client:
            assert app.state.replay_execution is None
            assert client.get("/dashboard/event-summary").json()["total_events"] == 0
            assert client.get("/experimental/replays/unknown").status_code == 401
            headers = {"Authorization": "Bearer " + token}
            assert client.get("/experimental/replays/unknown", headers=headers).status_code == 503
            assert client.post("/events", json={}).status_code == 403
        with TestClient(app) as remote:
            assert remote.get("/health").status_code == 403
        path = database_for(tmp_path, task)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT COUNT(*) FROM replay_runs").fetchone() == (0,)
            assert db.execute("SELECT COUNT(*) FROM detection_events").fetchone() == (0,)
    path.unlink()


def test_profile_db_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(awid3_replay, "_REFERENCE_GRANTS", {})
    binary = database_for(tmp_path, "binary")
    assert binary != database_for(tmp_path, "multiclass")
    with closing(sqlite3.connect(binary)) as db:
        db.execute("CREATE TABLE detection_events(source TEXT)")
        db.execute("CREATE TABLE replay_runs(input_source TEXT, provenance_json TEXT, csv_payload BLOB)")
        db.execute("INSERT INTO replay_runs VALUES ('synthetic_m2_binary', ?, NULL)",
                   ('{"bundle_identity":{"source":"SYNTHETIC"}}',))
        db.commit()
    with pytest.raises(ValueError, match="foreign replay"):
        database_for(tmp_path, "binary")
    with closing(sqlite3.connect(binary)) as db:
        db.execute("INSERT INTO detection_events VALUES ('AWID3_CSV_DERIVED_binary')")
        db.commit()
    with pytest.raises(PermissionError, match="REFERENCE_REPLAY_NOT_AUTHORIZED"):
        database_for(tmp_path, "binary")
    with pytest.raises(ValueError):
        database_for(tmp_path, "../other")


def test_no_staging_on_creation_or_failure(tmp_path):
    from hashlib import sha256
    from src.database.replay_repository import ReplayRepository

    db = tmp_path / "synthetic.db"
    repo = ReplayRepository(db)
    repo.initialize_database()
    key = "1" * 32
    sentinel = b"sentinel-private-csv-never-in-history"
    repo.create_replay(replay_id=key, input_source="fixture", input_mode="raw",
                       csv_sha256=sha256(sentinel).hexdigest(), total_rows=257,
                       provenance={}, csv_payload=sentinel, stage_payload=False)
    with closing(sqlite3.connect(db)) as conn:
        for expected in ("VALIDATED", "FAILED"):
            if expected == "FAILED":
                repo.mark_batch_failure(key, 0, "PREDICTOR_FAILED")
            assert conn.execute("SELECT status, csv_payload FROM replay_runs").fetchone() == (expected, None)
    assert sentinel not in db.read_bytes()


def test_history_blocks_nested_features():
    from types import SimpleNamespace as Record

    execution = Record(metadata=Record(canonical_labels=("Normal", "Attack")),
                       _projection=Record(model_artifact_sha256="m", preprocessing_state_sha256="s"))
    event = Record(predicted_label="Normal", confidence=None, alert=False, details={
        "classification": {"reason": "no_label_rule", "severity": None},
        "anomaly": {"reason": "anomaly_disabled", "severity": None},
        "replay": {"replay_id": "r", "row_index": 0, "input_mode": "raw", "execution_mode": "EXPERIMENTAL"},
        "inference_mode": "experimental", "anomaly_score": None,
        "model_artifact_sha256": "m", "preprocessing_state_sha256": "s",
    })
    args = (execution, [event], Record(input_mode="raw"), "r", 0)
    AWID3Execution.validate_history(*args)
    for key in ("replay", "classification", "anomaly"):
        event.details[key]["features"] = [0.0] * 71
        with pytest.raises(ValueError, match="unsafe event history"):
            AWID3Execution.validate_history(*args)
        del event.details[key]["features"]
