from contextlib import closing, nullcontext
from types import SimpleNamespace
import json
import sqlite3

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.api.predictor_integration import FeatureBatch
from src.api.schemas import DetectionEvent


TOKEN = "replay-fixture-token-" + "x" * 24
AUTH = {"Authorization": f"Bearer {TOKEN}"}
FEATURES = [f"feature_{index:02d}" for index in range(16)]
MAPPING_SHA = "1" * 64
STATE_SHA = "2" * 64
MODEL_SHA = "3" * 64


def manifest(mode="raw"):
    return {
        "input_source": "zenodo_v1_fixture",
        "input_mode": mode,
        "feature_schema_version": "1.0",
        "feature_columns": [{"name": name, "dtype": "float64"} for name in FEATURES],
        "feature_mapping_version": "1.0",
        "feature_mapping_sha256": MAPPING_SHA,
        "preprocessing_format_version": 2,
        "preprocessing_version": "2",
        "preprocessing_state_sha256": STATE_SHA,
        "fit_scope": "EXPERIMENTAL",
        "model_name": "fixture_model",
        "model_version": "0.1",
        "model_artifact_sha256": MODEL_SHA,
        "training_source_declared": "synthetic_fixture",
        "caller_attestation": "caller says synthetic",
    }


def csv_payload(rows=2, invalid_last=False):
    header = ",".join(FEATURES)
    lines = [header]
    for index in range(rows):
        values = [str(float(index + column)) for column in range(16)]
        if invalid_last and index == rows - 1:
            values[0] = "NaN"
        lines.append(",".join(values))
    return ("\n".join(lines) + "\n").encode()


class Verifier:
    def __init__(self, mismatch=False):
        self.calls = 0
        self.mismatch = mismatch

    def pin(self):
        declared = SimpleNamespace(**manifest())
        self.calls += 1
        projection = {
            "feature_mapping_version": declared.feature_mapping_version,
            "feature_mapping_sha256": ("9" * 64 if self.mismatch else declared.feature_mapping_sha256),
            "preprocessing_format_version": declared.preprocessing_format_version,
            "preprocessing_version": declared.preprocessing_version,
            "preprocessing_state_sha256": declared.preprocessing_state_sha256,
            "fit_scope": declared.fit_scope,
            "model_artifact_sha256": declared.model_artifact_sha256,
            "model_name": declared.model_name,
            "model_version": declared.model_version,
            "feature_schema_version": declared.feature_schema_version,
        }
        self.projection = projection
        return projection | {"execution_mode": "EXPERIMENTAL"}, projection

    def restore(self, pin):
        assert pin == self.projection | {"execution_mode": "EXPERIMENTAL"}
        return SimpleNamespace(app_provenance=lambda: self.projection)


class Processor:
    def __init__(self, fail_once_at=None):
        self.calls = []
        self.fail_once_at = fail_once_at

    def prepare_batch(self, *, manifest, rows, replay_id, start_row):
        self.calls.append((start_row, rows, manifest.input_mode))
        if self.fail_once_at == start_row:
            self.fail_once_at = None
            raise RuntimeError("private DATA transform error")
        return FeatureBatch(
            schema_version=manifest.feature_schema_version,
            preprocessing_version=manifest.preprocessing_version,
            feature_names=tuple(column.name for column in manifest.feature_columns),
            rows=rows,
        )


class FakeInference:
    def prepare_replay_events(self, batch, *, source, replay_id, start_row):
        return [
            DetectionEvent(
                event_id=f"temporary/{index}",
                timestamp="2026-12-10T00:00:00Z",
                source=source,
                predicted_label="BENIGN_FIXTURE",
                model_name="fixture_model",
                model_version="0.1",
                alert=False,
                details={"fixture": True},
            )
            for index, _ in enumerate(batch.rows)
        ]


def configured_app(tmp_path, *, rows_processor=None, mismatch=False):
    verifier = Verifier(mismatch=mismatch)
    processor = rows_processor or Processor()
    app = create_app(
        tmp_path / "events.sqlite3",
        experimental_inference=FakeInference(),
        experimental_inference_token=TOKEN,
    )
    app.state.replay_execution = SimpleNamespace(
        pin=verifier.pin, restore=verifier.restore, verified_batch=lambda expected: nullcontext(),
        prepare_batch=processor.prepare_batch, inference=app.state.experimental_inference,
    )
    return app, verifier, processor


def create_replay(client, payload, declared=None, idempotency_key="a" * 32):
    headers = AUTH | {
        "Content-Type": "text/csv",
        "X-Replay-Manifest": json.dumps(declared or manifest()),
        "Idempotency-Key": idempotency_key,
    }
    return client.post("/experimental/replays", content=payload, headers=headers)


def test_raw_replay_create_batch_retry_and_provenance(tmp_path):
    app, verifier, processor = configured_app(tmp_path)
    payload = csv_payload(2)
    with TestClient(app) as client:
        created = create_replay(client, payload)
        assert created.status_code == 201, created.text
        replay = created.json()
        assert replay["status"] == "VALIDATED"
        assert replay["total_rows"] == 2
        assert replay["provenance"]["caller_attestation"]["trust"] == "CALLER_DECLARED_ONLY"
        assert verifier.calls == 1

        batch_request = {"start_row": 0, "row_count": 2}
        first = client.post(
            f"/experimental/replays/{replay['replay_id']}/batches",
            json=batch_request,
            headers=AUTH,
        )
        assert first.status_code == 200, first.text
        result = first.json()
        assert result["status"] == "COMPLETED"
        assert result["committed_rows"] == 2
        assert [event["event_id"] for event in result["events"]] == [
            f"replay/{replay['replay_id']}/0",
            f"replay/{replay['replay_id']}/1",
        ]
        assert [call[0] for call in processor.calls] == [0]
        assert processor.calls[0][2] == "raw"

        retry = client.post(
            f"/experimental/replays/{replay['replay_id']}/batches",
            json=batch_request,
            headers=AUTH,
        )
        assert retry.status_code == 200
        assert retry.json()["events"] == result["events"]
        assert len(processor.calls) == 1

        status = client.get(f"/experimental/replays/{replay['replay_id']}", headers=AUTH)
        assert status.status_code == 200
        assert status.json()["status"] == "COMPLETED"
        assert "csv_payload" not in status.json()
        assert len(client.get("/events").json()) == 2


def test_late_invalid_row_rejects_entire_file_before_verification_or_inference(tmp_path):
    processor = Processor()
    app, verifier, _ = configured_app(tmp_path, rows_processor=processor)
    payload = csv_payload(257, invalid_last=True)
    with TestClient(app) as client:
        response = create_replay(client, payload)
        assert response.status_code == 422
        assert verifier.calls == 0
        assert processor.calls == []
        assert client.get("/events").json() == []


def test_manifest_artifact_checksum_mismatch_is_rejected(tmp_path):
    app, verifier, processor = configured_app(tmp_path, mismatch=True)
    with TestClient(app) as client:
        response = create_replay(client, csv_payload(1))
        assert response.status_code == 422
        assert verifier.calls == 1
        assert processor.calls == []
        assert client.get("/events").json() == []


def test_batch_failure_is_partial_and_retry_keeps_previous_batch(tmp_path):
    processor = Processor(fail_once_at=256)
    app, _, _ = configured_app(tmp_path, rows_processor=processor)
    payload = csv_payload(257)
    with TestClient(app) as client:
        created = create_replay(client, payload)
        assert created.status_code == 201, created.text
        replay_id = created.json()["replay_id"]

        first = client.post(
            f"/experimental/replays/{replay_id}/batches",
            json={"start_row": 0, "row_count": 256},
            headers=AUTH,
        )
        assert first.status_code == 200
        assert first.json()["committed_rows"] == 256

        failed = client.post(
            f"/experimental/replays/{replay_id}/batches",
            json={"start_row": 256, "row_count": 1},
            headers=AUTH,
        )
        assert failed.status_code == 500
        failure = failed.json()["detail"]
        assert failure["status"] == "PARTIAL"
        assert failure["committed_rows"] == 256
        assert failure["failed_start_row"] == 256
        assert failure["error_code"] == "PREDICTOR_FAILED"
        status = client.get(f"/experimental/replays/{replay_id}", headers=AUTH).json()
        assert status["status"] == "PARTIAL"
        assert status["committed_rows"] == 256

        retried = client.post(
            f"/experimental/replays/{replay_id}/batches",
            json={"start_row": 256, "row_count": 1},
            headers=AUTH,
        )
        assert retried.status_code == 200
        assert retried.json()["status"] == "COMPLETED"
        assert retried.json()["committed_rows"] == 257
        with closing(sqlite3.connect(tmp_path / "events.sqlite3")) as db, db:
            assert db.execute("SELECT COUNT(*) FROM detection_events").fetchone()[0] == 257
    (tmp_path / "events.sqlite3").unlink()


def test_replay_routes_require_configured_bearer_auth(tmp_path):
    app, _, _ = configured_app(tmp_path)
    with TestClient(app) as client:
        response = client.post(
            "/experimental/replays",
            content=csv_payload(1),
            headers={"Content-Type": "text/csv", "X-Replay-Manifest": json.dumps(manifest())},
        )
        assert response.status_code == 401


def test_replay_route_fails_closed_without_verifier_or_token(tmp_path):
    app = create_app(tmp_path / "events.sqlite3")
    with TestClient(app) as client:
        response = client.post(
            "/experimental/replays",
            content=csv_payload(1),
            headers={"Content-Type": "text/csv", "X-Replay-Manifest": json.dumps(manifest())},
        )
        assert response.status_code == 503



def test_create_retry_uses_same_idempotency_key_and_rejects_changed_input(tmp_path):
    app, verifier, processor = configured_app(tmp_path)
    payload = csv_payload(1)
    with TestClient(app) as client:
        first = create_replay(client, payload, idempotency_key="d" * 32)
        retry = create_replay(client, payload, idempotency_key="d" * 32)
        assert first.status_code == retry.status_code == 201
        assert first.json()["replay_id"] == retry.json()["replay_id"]
        assert first.json()["csv_sha256"] == retry.json()["csv_sha256"]
        assert verifier.calls == 2

        conflict = create_replay(
            client, csv_payload(2), idempotency_key="d" * 32
        )
        assert conflict.status_code == 409
        assert processor.calls == []
        assert client.get("/events").json() == []



def test_prepared_mode_is_explicitly_passed_to_feature_processor(tmp_path):
    app, _, processor = configured_app(tmp_path)
    with TestClient(app) as client:
        created = create_replay(
            client, csv_payload(1), declared=manifest("prepared"), idempotency_key="e" * 32
        )
        assert created.status_code == 201, created.text
        replay_id = created.json()["replay_id"]
        response = client.post(
            f"/experimental/replays/{replay_id}/batches",
            json={"start_row": 0, "row_count": 1},
            headers=AUTH,
        )
        assert response.status_code == 200, response.text
        assert processor.calls[0][2] == "prepared"
