"""Opt-in only. Exercise the four approved localhost replays, no retained DB."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory

import httpx
import pytest

from scripts.awid3_demo import replay
from src.api.awid3_adapter import approval_for
from src.api.awid3_replay import database_for
from tests.api.check_m2_localhost import free_port, server


def snapshot(path, task, rows):
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM replay_runs WHERE csv_payload IS NOT NULL").fetchone() == (0,)
        records = db.execute("SELECT * FROM detection_events ORDER BY event_id").fetchall()
        assert len(records) == rows
        assert db.execute("SELECT count(*) FROM replay_event_rows").fetchone() == (rows,)
        for event_id, timestamp, source, label, confidence, model, version, alert, text in records:
            details = json.loads(text)
            assert source == "AWID3_CSV_DERIVED_" + task
            assert model == "xgboost" and version == "m2-v1"
            assert confidence is None and details["anomaly_score"] is None
            assert bool(alert) == (label != "Normal")
            assert details["classification"]["severity"] == ("MEDIUM" if alert else None)
            assert details["model_artifact_sha256"] == approval_for(task).fingerprint
            assert set(details) == {"inference_mode", "anomaly_score", "classification", "anomaly",
                                    "replay", "model_artifact_sha256", "preprocessing_state_sha256"}
            assert details["replay"]["execution_mode"] == "EXPERIMENTAL"
        for (data,) in db.execute("SELECT provenance_json FROM replay_runs"):
            pin = json.loads(data)["bundle_identity"]
            assert pin["manifest_sha256"] == approval_for(task).manifest
            assert pin["reference_scope"] == "AWID3 Validation Reference"
            assert pin["source"] == "AWID3_CSV_DERIVED" and pin["task"] == task
            assert pin["evaluation"] == "EXPLORATORY" and pin["capture_independent"] is False
            assert pin["fit_scope"] == "TRAIN_ONLY"
            assert not ({"raw", "prepared", "predictions", "probabilities"} & set(pin))
    return records


@contextmanager
def processes(task, port, directory, token):
    api = f"http://127.0.0.1:{port}"
    env = dict(os.environ, AWID3_DEMO_DIR=str(directory), AWID3_DEMO_TOKEN=token)
    with server(["scripts.awid3_demo", "serve", task, "--port", str(port)], env, api + "/health"):
        ui_port = free_port()
        ui = f"http://127.0.0.1:{ui_port}"
        ui_env = {k: v for k, v in os.environ.items() if not k.startswith("AWID3_")}
        ui_env["WIFI_AI_API_BASE_URL"] = api
        with server(["streamlit", "run", "src/app/main.py", "--server.address=127.0.0.1",
                     "--server.headless=true", f"--server.port={ui_port}",
                     "--browser.gatherUsageStats=false"], ui_env, ui + "/_stcore/health"):
            print(task, "API", port, "UI", ui_port, flush=True)
            yield api, ui


def run_reference(task, browser=None):
    root = Path(os.environ["AWID3_ROOT"])
    port = free_port()
    token = secrets.token_hex(32)
    with TemporaryDirectory() as scratch:
        directory = Path(scratch)
        path = database_for(directory, task)
        with processes(task, port, directory, token) as (api, _):
            with closing(sqlite3.connect(path)) as db:
                db.execute("""CREATE TRIGGER reject_tail BEFORE INSERT ON replay_event_rows
                    WHEN NEW.row_index=256 BEGIN SELECT RAISE(ABORT,'rollback test'); END""")
            with pytest.raises(httpx.HTTPStatusError) as failure:
                replay(root, task, "raw", token, port)
            assert failure.value.response.status_code == 500
            prefix = snapshot(path, task, 256)
            with closing(sqlite3.connect(path)) as db:
                assert db.execute("SELECT status,committed_rows FROM replay_runs").fetchall() == [("PARTIAL", 256)]
                db.execute("DROP TRIGGER reject_tail")
            print(task, "rollback PARTIAL 256, no CSV retained")
        with processes(task, port, directory, token) as (api, _):
            replay(root, task, "raw", token, port)
            assert set(prefix) <= set(snapshot(path, task, 257))
            replay(root, task, "prepared", token, port)
            before = snapshot(path, task, 514)
        with processes(task, port, directory, token) as (api, ui):
            for mode in ("raw", "prepared"):
                replay(root, task, mode, token, port)
            assert snapshot(path, task, 514) == before
            with closing(sqlite3.connect(path)) as db:
                assert db.execute("SELECT status,committed_rows FROM replay_runs").fetchall() == [
                    ("COMPLETED", 257), ("COMPLETED", 257)]
                assert db.execute("SELECT batch_start,batch_size,count(*) FROM replay_event_rows "
                                  "GROUP BY batch_start,batch_size ORDER BY batch_start").fetchall() == [
                                      (0, 256, 512), (256, 1, 2)]
            summary = httpx.get(api + "/dashboard/event-summary", trust_env=False).json()
            alerts = sum(row[7] for row in before)
            assert (summary["total_events"], summary["total_alerts"],
                    summary["non_alert_events"]) == (514, alerts, 514 - alerts)
            print(task, "restart + retry unchanged", 514, alerts, 514 - alerts, flush=True)
            if browser:
                browser(ui, api, task)
        path.unlink()
    assert not directory.exists()
    print(task, "temporary database and sidecars removed", flush=True)


@pytest.mark.parametrize("task", ["binary", "multiclass"])
def test_reference_replay(task):
    run_reference(task)
