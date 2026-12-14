import asyncio
import json
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from src.alerts.rules import AlertPolicy, AnomalyRule, LabelRule, evaluate_alert
from src.api import inference
from src.api.inference import ExperimentalInference
from src.api.predictor_integration import FeatureBatch
from src.api.main import create_app
from src.api.predictor_integration import (
    AnomalyMetadata,
    FeatureColumn,
    PredictorMetadata,
    PredictorMetadataError,
)
from src.api.schemas import PredictionRecord
from src.database.repository import DatabaseUnavailable


ENDPOINT = "/experimental/inference"
TEST_TOKEN = "fixture_" * 5
AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}
BODY_LIMIT = 2_097_152


@pytest.fixture
def setup(tmp_path):
    metadata = PredictorMetadata(
        model_name="fixture", model_version="1", feature_schema_version="fixture-columns",
        preprocessing_version="fixture-preprocessing",
        features=(FeatureColumn(name="signal", dtype="float"),),
        canonical_labels=("BENIGN_FIXTURE", "ATTACK_FIXTURE"),
        confidence_calibrated=False,
        anomaly=AnomalyMetadata(direction="higher", minimum=0, maximum=10),
    )
    policy = AlertPolicy(
        model_name=metadata.model_name, model_version=metadata.model_version,
        confidence_calibrated=False, known_labels=metadata.canonical_labels,
        label_rules=(LabelRule(label="ATTACK_FIXTURE", severity="fixture-attack", min_confidence=None),),
        anomaly_rule=AnomalyRule(
            severity="fixture-anomaly", direction="at_or_above", threshold=5,
            minimum_score=0, maximum_score=10,
        ),
    )
    predictor = Mock(spec=["metadata", "predict"])
    predictor.metadata = metadata

    def predict(rows):
        return [
            PredictionRecord(
                predicted_label="ATTACK_FIXTURE" if value == 2.0 else "BENIGN_FIXTURE",
                model_name=metadata.model_name,
                model_version=metadata.model_version,
                anomaly_score=7.0 if value == 3.0 else None,
            )
            for (value,) in rows
        ]

    predictor.predict.side_effect = predict
    app = create_app(
        tmp_path / "events.sqlite3",
        experimental_inference=ExperimentalInference(predictor, expected=metadata, policy=policy),
        experimental_inference_token=TEST_TOKEN,
    )
    payload = {
        "source": "synthetic", "schema_version": metadata.feature_schema_version,
        "preprocessing_version": metadata.preprocessing_version, "feature_names": ["signal"],
        "rows": [[1.0], [2.0], [1.0], [3.0]],
    }
    return app, predictor, policy, payload


def test_predictions_alerts_and_persisted_results(setup):
    app, predictor, _, payload = setup
    with TestClient(app, headers=AUTH) as client:
        response = client.post(ENDPOINT, json=payload)
        assert response.status_code == 201, response.text
        events = response.json()
        predictor.predict.assert_called_once_with(((1.0,), (2.0,), (1.0,), (3.0,)))
        assert [event["predicted_label"] for event in events] == [
            "BENIGN_FIXTURE", "ATTACK_FIXTURE", "BENIGN_FIXTURE", "BENIGN_FIXTURE"
        ]
        assert [event["alert"] for event in events] == [False, True, False, True]
        ids = {event["event_id"] for event in events}
        assert len(ids) == 4 and all(event_id.startswith("experimental/") for event_id in ids)
        assert all(
            datetime.fromisoformat(event["timestamp"]).utcoffset() == timedelta(0)
            for event in events
        )
        assert all(event["confidence"] is None for event in events)
        assert all(event["details"]["inference_mode"] == "experimental" for event in events)
        assert events[0]["details"]["anomaly_score"] is None
        assert events[1]["details"]["classification"]["severity"] == "fixture-attack"
        assert events[3]["details"]["anomaly_score"] == 7.0
        assert events[3]["details"]["anomaly"]["severity"] == "fixture-anomaly"
        assert {item["event_id"]: item for item in client.get("/events").json()} == {
            event["event_id"]: event for event in events
        }
        assert {item["event_id"] for item in client.get("/events?alert=true").json()} == {
            events[1]["event_id"], events[3]["event_id"]
        }
        assert client.post("/inference", json=payload).status_code == 404


@pytest.mark.parametrize("stage", ["prediction", "invalid_output", "alert"])
def test_prepare_failure_never_writes_partial_events(setup, monkeypatch, stage):
    app, predictor, policy, payload = setup
    failure = RuntimeError("private feature value")
    if stage == "prediction":
        predictor.predict.side_effect = failure
    elif stage == "invalid_output":
        records = predictor.predict.side_effect(((1.0,), (2.0,), (1.0,), (3.0,)))
        records[-1] = records[-1].model_copy(update={"predicted_label": "UNKNOWN_FIXTURE"})
        predictor.predict.side_effect = None
        predictor.predict.return_value = records
    else:
        first = evaluate_alert(
            predictor.predict.side_effect(((1.0,),))[0],
            policy,
        )
        monkeypatch.setattr(inference, "evaluate_alert", Mock(side_effect=[first, failure]))
    with TestClient(app, headers=AUTH) as client:
        response = client.post(ENDPOINT, json=payload)
        assert response.status_code == 500
        assert response.json() == {"detail": "Experimental inference failed"}
        assert client.get("/events").json() == []


@pytest.mark.parametrize("changes", [
    {"rows": [["private feature value"]]},
    {"rows": [[1]]},
    {"feature_names": ["wrong"]},
    {"schema_version": "wrong"},
    {"mode": "official"},
])
def test_invalid_request_does_not_reach_predictor(setup, changes):
    app, predictor, _, payload = setup
    with TestClient(app, headers=AUTH) as client:
        response = client.post(ENDPOINT, json=payload | changes)
        assert response.status_code == 422
        assert "private feature value" not in response.text
        predictor.predict.assert_not_called()
        assert client.get("/events").json() == []


def test_missing_predictor_keeps_legacy_write_available(setup, tmp_path):
    _, _, _, payload = setup
    app = create_app(tmp_path / "legacy.sqlite3")
    legacy = {
        "event_id": "legacy/1", "timestamp": "2026-01-01T00:00:00Z", "source": "fixture",
        "predicted_label": "BENIGN_FIXTURE", "model_name": "fixture", "model_version": "1",
        "alert": False, "details": {},
    }
    with TestClient(app) as client:
        assert client.post(ENDPOINT, json=payload).status_code == 503
        body = json.dumps(legacy).encode() + b" " * BODY_LIMIT
        assert client.post("/events", content=body, headers={
            "Content-Type": "application/json"
        }).status_code == 201
        assert client.get("/events").json()[0]["event_id"] == "legacy/1"


def test_database_failure_reports_committed_prefix_and_stops(setup, monkeypatch):
    app, _, _, payload = setup
    repository = app.state.event_repository
    insert = repository.insert_event
    write = Mock(side_effect=[None, DatabaseUnavailable("private database path")])

    def fail_on_second(event):
        write(event)
        return insert(event)

    monkeypatch.setattr(repository, "insert_event", fail_on_second)
    with TestClient(app, headers=AUTH) as client:
        response = client.post(ENDPOINT, json=payload)
        assert response.status_code == 503
        persisted = client.get("/events").json()
        assert len(persisted) == 1
        assert response.json() == {"detail": {
            "message": "Inference event write failed",
            "persisted_event_ids": [persisted[0]["event_id"]],
        }}
        assert write.call_count == 2


def test_policy_cannot_claim_calibration_missing_from_metadata(setup):
    _, predictor, policy, _ = setup
    with pytest.raises(PredictorMetadataError, match="alert policy"):
        ExperimentalInference(
            predictor, expected=predictor.metadata,
            policy=policy.model_copy(update={"confidence_calibrated": True}),
        )


def test_empty_batch_is_a_no_op(setup):
    app, predictor, _, payload = setup
    with TestClient(app, headers=AUTH) as client:
        response = client.post(ENDPOINT, json=payload | {"rows": []})
        assert response.status_code == 201
        assert response.json() == []
        predictor.predict.assert_not_called()
        assert client.get("/events").json() == []


@pytest.mark.parametrize("credential", [None, "wrong-credential"])
def test_configured_predictor_requires_authentication(setup, credential):
    app, predictor, _, payload = setup
    headers = {} if credential is None else {"Authorization": f"Bearer {credential}"}
    with TestClient(app) as client:
        response = client.post(ENDPOINT, json=payload, headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        predictor.predict.assert_not_called()
        assert client.get("/events").json() == []


def test_app_refuses_to_configure_inference_without_token(setup, tmp_path):
    app, _, _, _ = setup
    with pytest.raises(ValueError, match="bearer token"):
        create_app(
            tmp_path / "unprotected.sqlite3",
            experimental_inference=app.state.experimental_inference,
        )


@pytest.mark.parametrize("size", [128 * 1024, BODY_LIMIT])
def test_accepts_valid_json_at_or_below_byte_limit(setup, size):
    app, predictor, _, payload = setup
    body = json.dumps(payload).encode()
    body += b" " * (size - len(body))
    with TestClient(app, headers=AUTH) as client:
        response = client.post(ENDPOINT, content=body, headers={"Content-Type": "application/json"})
        assert response.status_code == 201
        predictor.predict.assert_called_once()
        assert len(client.get("/events").json()) == len(payload["rows"])


@pytest.mark.parametrize("configured", [False, True])
@pytest.mark.parametrize("framing", ["declared", "streamed", "understated"])
def test_oversized_body_stops_before_predictor_or_storage(
    setup, tmp_path, monkeypatch, configured, framing
):
    app, predictor, _, _ = setup
    if not configured:
        app = create_app(tmp_path / "no-predictor.sqlite3")
    repository = app.state.event_repository
    insert = Mock(wraps=repository.insert_event)
    monkeypatch.setattr(repository, "insert_event", insert)
    headers = [(b"content-type", b"application/json")]
    if configured:
        headers.append((b"authorization", AUTH["Authorization"].encode()))
    if framing != "streamed":
        length = BODY_LIMIT + 1 if framing == "declared" else 1
        headers.append((b"content-length", str(length).encode()))

    chunks = iter((b" " * BODY_LIMIT, b" "))
    reads = []
    messages = []

    async def receive():
        chunk = next(chunks)
        reads.append(len(chunk))
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": "POST", "scheme": "http", "path": ENDPOINT,
        "raw_path": ENDPOINT.encode(), "root_path": "", "query_string": b"",
        "headers": headers, "client": ("127.0.0.1", 12345), "server": ("localhost", 80),
    }
    with TestClient(app) as client:
        asyncio.run(app(scope, receive, send))
        assert messages[0]["status"] == 413
        assert json.loads(messages[1]["body"]) == {"detail": "Payload too large"}
        # Header overflow reads no body. Stream overflow stops before the unfinished tail.
        assert reads == ([] if framing == "declared" else [BODY_LIMIT, 1])
        predictor.predict.assert_not_called()
        insert.assert_not_called()
        assert client.get("/events").json() == []



def test_replay_event_preparation_is_deterministic_and_does_not_persist(setup):
    _, predictor, policy, _ = setup
    metadata = predictor.metadata
    inference = ExperimentalInference(predictor, expected=metadata, policy=policy)
    batch = FeatureBatch(
        schema_version=metadata.feature_schema_version,
        preprocessing_version=metadata.preprocessing_version,
        feature_names=("signal",),
        rows=((1.0,), (2.0,)),
    )

    events = inference.prepare_replay_events(
        batch,
        source="synthetic_replay",
        replay_id="a" * 32,
        start_row=7,
    )

    assert [event.event_id for event in events] == [
        "replay/" + "a" * 32 + "/7",
        "replay/" + "a" * 32 + "/8",
    ]
    assert [event.predicted_label for event in events] == [
        "BENIGN_FIXTURE",
        "ATTACK_FIXTURE",
    ]
    assert [event.alert for event in events] == [False, True]
    assert all(event.source == "synthetic_replay" for event in events)
    predictor.predict.assert_called_once_with(((1.0,), (2.0,)))
