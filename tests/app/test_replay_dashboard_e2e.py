"""Synthetic XGBoost replay through SQLite and all three persisted dashboard views."""
from contextlib import closing
from dataclasses import asdict
import json
import os
from pathlib import Path
import runpy
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.alerts.rules import AlertPolicy, LabelRule
from src.api.main import create_app
from src.api.predictor import MockPredictor
from src.api.replay_runtime import ReplayRuntimeConfig
from src.app import mock_events
from src.data.preprocessing import DataPreprocessor

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "http://synthetic-replay.test"
SUMMARY = "/dashboard/event-summary"
REPLAYS = "/experimental/replays"
KEY = "b" * 32
RUN = f"{REPLAYS}/{KEY}"
TOKEN = "synthetic-local-test-" * 2
AUTH = {"Authorization": f"Bearer {TOKEN}"}
NAMES = tuple(f"feature_{i:02d}" for i in range(16))
SOURCE = "synthetic_replay_e2e"


def submit(client, mode, rows):
    identity = client.app.state.replay_execution.bundle.identity
    manifest = dict(
        identity.app_provenance(), input_source=SOURCE, input_mode=mode,
        feature_columns=[{"name": name, "dtype": "float64"} for name in NAMES],
        training_source_declared="synthetic",
    )
    lines = [",".join(NAMES), *(",".join(map(str, row)) for row in rows)]
    response = client.post(REPLAYS, content=("\n".join(lines) + "\n").encode(), headers=AUTH | {
        "Idempotency-Key": KEY, "Content-Type": "text/csv",
        "X-Replay-Manifest": json.dumps(manifest),
    })
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["replay_id"] == KEY and created["total_rows"] == 3
    assert created["provenance"]["verified"] == identity.app_provenance()
    assert created["provenance"]["execution_mode"] == "EXPERIMENTAL"


def batch(client, start, count, expected=200):
    response = client.post(RUN + "/batches", headers=AUTH,
                           json={"start_row": start, "row_count": count})
    assert response.status_code == expected, response.text
    return response.json()


def check_views(client, events, monkeypatch):
    requests = []

    def dispatch(url, *, timeout, params=None):
        assert url in (ORIGIN + SUMMARY, ORIGIN + "/events")
        path = url.removeprefix(ORIGIN)
        requests.append((path, params))
        return client.get(path, params=params)

    monkeypatch.setenv("WIFI_AI_API_BASE_URL", ORIGIN)
    monkeypatch.setattr(httpx, "get", dispatch)
    ui = AppTest.from_file(str(ROOT / "src/app/main.py"), default_timeout=15).run()
    assert not ui.exception and not ui.error
    assert (SUMMARY, None) in requests
    assert {m.label: m.value for m in ui.metric} == {
        "Total Events": "3", "Total Alerts": "2", "Non-alert Events": "1", "Alert Rate": "66.7%",
    }
    assert any("not official real-world attack statistics" in c.value for c in ui.caption)

    for page in ("Tổng quan", "Detection History", "Alert Management"):
        alerts_only = page == "Alert Management"
        if page != "Tổng quan":
            requests.clear()
            ui.sidebar.radio[0].set_value(page).run()
            assert not ui.exception and not ui.error
        assert ui.sidebar.radio[0].value == page
        assert any(path == "/events" and params.get("alert") == (True if alerts_only else None)
                   for path, params in requests)
        expected = {e["event_id"]: e for e in events if not alerts_only or e["alert"]}
        table = ui.dataframe[0].value.set_index("event_id")
        assert table.index.is_unique
        assert set(table.index) == set(expected)
        assert set(table["display_mode"]) == {"EXPERIMENTAL (khai báo)"}
        assert table[["confidence", "anomaly_score"]].isna().all().all()
        for event_id, event in expected.items():
            for field in ("source", "model_name", "model_version", "predicted_label", "alert"):
                assert table.loc[event_id, field] == event[field]
            if event["alert"]:
                assert table.loc[event_id, "classification_severity"] == "fixture-alert"


@pytest.mark.parametrize("mode", ["raw", "prepared"])
def test_verified_replay_to_dashboard(mode, tmp_path, monkeypatch):
    with TemporaryDirectory(dir=tmp_path) as scratch:
        directory = Path(scratch)
        if "APP_AI_ZIP" in os.environ:
            adapter = runpy.run_path(str(ROOT / "tests/api/ai_handoff.py"))
            files = adapter["prefitted_files"](os.environ["APP_AI_ZIP"], directory)
        else:
            build = runpy.run_path(str(ROOT / "tests/models/fixtures/app12_model_artifact.py"))
            files = build["build_fixture"](directory)
        artifact, manifest, mapping, state, raw, reference = files
        metadata = json.loads(manifest.read_text(encoding="utf-8"))
        # Use pre-export predictions as the oracle. No AWID3 severity assumptions.
        flagged = reference[0]["predicted_label"]
        other = next(i for i, item in enumerate(reference) if item["predicted_label"] != flagged)
        indices = [0, other, 0]
        policy = AlertPolicy(
            model_name=metadata["model_name"], model_version=metadata["model_version"],
            known_labels=metadata["class_order"], confidence_calibrated=False, anomaly_rule=None,
            label_rules=(LabelRule(label=flagged, severity="fixture-alert", min_confidence=None),),
        )
        database = directory / "events.db"
        api = create_app(database, experimental_inference_token=TOKEN,
                         experimental_replay_runtime=ReplayRuntimeConfig(
                             artifact, manifest, mapping, state, policy))
        no_mock = Mock(side_effect=AssertionError("Unexpected mock fallback"))
        monkeypatch.setattr(mock_events, "load_mock_events", no_mock)
        monkeypatch.setattr(MockPredictor, "predict", no_mock)

        with TestClient(api) as client:
            bundle = api.state.replay_execution.bundle
            assert bundle.identity.model_name == "xgboost"
            assert bundle.identity.model_artifact_sha256 == metadata["model_artifact_sha256"]
            rows = raw[indices]
            if mode == "prepared":
                rows = bundle.transform_raw(rows, feature_names=NAMES).matrix

            # Count only replay transforms, excluding generation of the prepared input.
            transform = DataPreprocessor.transform
            transforms = []

            def track(self, matrix, **kwargs):
                transforms.append(len(matrix))
                return transform(self, matrix, **kwargs)

            monkeypatch.setattr(DataPreprocessor, "transform", track)
            submit(client, mode, rows)
            prefix = batch(client, 0, 1)["events"]

            # Abort the last mapping insert after the first row of batch two was written.
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("""CREATE TRIGGER stop_last BEFORE INSERT ON replay_event_rows
                              WHEN NEW.row_index=2 BEGIN SELECT RAISE(ABORT,'fixture'); END""")
            failure = batch(client, 1, 2, expected=500)["detail"]
            assert failure["error_code"] == "SQLITE_WRITE_FAILED"
            status = client.get(RUN, headers=AUTH).json()
            assert (status["status"], status["committed_rows"], status["next_row"]) == ("PARTIAL", 1, 1)
            assert client.get("/events").json() == prefix
            assert batch(client, 0, 1)["events"] == prefix
            with closing(sqlite3.connect(database)) as db, db:
                assert db.execute("SELECT row_index FROM replay_event_rows").fetchall() == [(0,)]
                db.execute("DROP TRIGGER stop_last")

            last = batch(client, 1, 2)
            assert last["status"] == "COMPLETED" and last["committed_rows"] == 3
            assert batch(client, 1, 2)["events"] == last["events"]
            assert batch(client, 0, 1)["events"] == prefix
            assert transforms == ([1, 2, 2] if mode == "raw" else [])
            events = prefix + last["events"]
            assert [e["alert"] for e in events] == [True, False, True]
            for i, event in enumerate(events):
                assert event["event_id"] == f"replay/{KEY}/{i}"
                assert event["source"] == SOURCE
                assert reference[indices[i]].items() <= event.items()
                assert event["details"]["replay"] == {
                    "replay_id": KEY, "row_index": i, "input_mode": mode,
                    "execution_mode": "EXPERIMENTAL",
                }
                assert event["confidence"] is None and event["details"]["anomaly_score"] is None

            with closing(sqlite3.connect(database)) as db:
                pin, payload = db.execute(
                    "SELECT provenance_json, csv_payload FROM replay_runs WHERE replay_id=?", (KEY,)
                ).fetchone()
                assert json.loads(pin)["bundle_identity"] == asdict(bundle.identity)
                assert payload is None
                assert db.execute(
                    "SELECT row_index, event_id FROM replay_event_rows ORDER BY row_index"
                ).fetchall() == [(i, e["event_id"]) for i, e in enumerate(events)]
                count, alerts = db.execute("SELECT COUNT(*), SUM(alert) FROM detection_events").fetchone()
                assert (count, alerts) == (3, 2)
                days = db.execute("""SELECT substr(timestamp,1,10), count(*), sum(alert)
                                     FROM detection_events GROUP BY 1 ORDER BY 1""").fetchall()

            assert {e["event_id"]: e for e in client.get("/events").json()} == {
                e["event_id"]: e for e in events
            }
            summary = client.get(SUMMARY).json()
            assert (summary["total_events"], summary["total_alerts"]) == (count, alerts)
            assert summary["non_alert_events"] == count - alerts
            assert summary["alert_rate"] == alerts / count
            assert summary["source_distribution"] == [{"category": SOURCE, "count": count}]
            assert {x["category"]: x["count"] for x in summary["label_distribution"]} == {
                flagged: 2, reference[other]["predicted_label"]: 1,
            }
            assert summary["timeline"] == [
                {"date": day, "total_events": n, "total_alerts": a} for day, n, a in days
            ]
            check_views(client, events, monkeypatch)
            no_mock.assert_not_called()

        assert api.state.replay_execution is None
        database.unlink()
    assert not directory.exists()
