"""Exercise experimental inference and persisted Overview against the same database."""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.alerts.rules import AlertPolicy, AnomalyRule, LabelRule
from src.api import inference
from src.api.inference import ExperimentalInference
from src.api.main import create_app
from src.api.predictor_integration import AnomalyMetadata, FeatureColumn, PredictorMetadata
from src.api.schemas import PredictionRecord
from src.app import mock_events
from src.database.repository import DatabaseUnavailable


APP_PATH = Path(__file__).resolve().parents[2] / "src/app/main.py"
API_ORIGIN = "http://dashboard-e2e.test"
SUMMARY_PATH = "/dashboard/event-summary"
TOKEN = "e2e_fixture_" * 4
TIMESTAMP = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


class FixedClock(datetime):
    @classmethod
    def now(cls, tz=None):
        assert tz == timezone.utc
        return TIMESTAMP


def test_experimental_inference_reaches_persisted_overview(tmp_path, monkeypatch):
    monkeypatch.setattr(inference, "datetime", FixedClock)
    metadata = PredictorMetadata(
        model_name="e2e-fixture",
        model_version="test",
        feature_schema_version="e2e-columns",
        preprocessing_version="e2e-preprocessing",
        features=(FeatureColumn(name="signal", dtype="float"),),
        canonical_labels=("BENIGN_FIXTURE", "SIGNAL_FIXTURE"),
        confidence_calibrated=True,  # Fixture metadata to exercise optional confidence.
        anomaly=AnomalyMetadata(direction="higher", minimum=0, maximum=10),
    )
    policy = AlertPolicy(
        model_name=metadata.model_name,
        model_version=metadata.model_version,
        known_labels=metadata.canonical_labels,
        confidence_calibrated=True,
        label_rules=(LabelRule(
            label="SIGNAL_FIXTURE", severity="fixture-label-severity", min_confidence=0.7,
        ),),
        anomaly_rule=AnomalyRule(
            direction="at_or_above", threshold=5,
            minimum_score=0, maximum_score=10, severity="fixture-anomaly-severity",
        ),
    )

    def predict(rows):
        return [
            PredictionRecord(
                predicted_label="SIGNAL_FIXTURE" if value == 2.0 else "BENIGN_FIXTURE",
                model_name=metadata.model_name,
                model_version=metadata.model_version,
                confidence=0.8 if value == 2.0 else None,
                anomaly_score={1.0: None, 2.0: 1.25, 3.0: 8.5}[value],
            )
            for (value,) in rows
        ]

    predictor = Mock(spec=["metadata", "predict"])
    predictor.metadata = metadata
    predictor.predict.side_effect = predict
    api = create_app(
        tmp_path / "inference-dashboard.sqlite3",
        experimental_inference=ExperimentalInference(predictor, expected=metadata, policy=policy),
        experimental_inference_token=TOKEN,
    )
    payload = {
        "source": "synthetic_e2e",
        "schema_version": metadata.feature_schema_version,
        "preprocessing_version": metadata.preprocessing_version,
        "feature_names": ["signal"],
        "rows": [[1.0], [2.0], [3.0]],
    }
    mock_loader = Mock(side_effect=AssertionError("Persisted Overview must not load mock events"))
    monkeypatch.setattr(mock_events, "load_mock_events", mock_loader)
    monkeypatch.setenv("WIFI_AI_API_BASE_URL", API_ORIGIN)

    with TestClient(api) as client:
        response = client.post(
            "/experimental/inference", json=payload, headers={"Authorization": f"Bearer {TOKEN}"}
        )
        assert response.status_code == 201, response.text
        events = response.json()
        predictor.predict.assert_called_once_with(((1.0,), (2.0,), (3.0,)))
        assert [row["predicted_label"] for row in events] == [
            "BENIGN_FIXTURE", "SIGNAL_FIXTURE", "BENIGN_FIXTURE"
        ]
        assert [row["alert"] for row in events] == [False, True, True]
        assert [row["confidence"] for row in events] == [None, 0.8, None]
        assert [row["details"]["anomaly_score"] for row in events] == [None, 1.25, 8.5]
        assert events[1]["details"]["classification"]["severity"] == "fixture-label-severity"
        assert events[1]["details"]["anomaly"]["severity"] is None
        assert events[2]["details"]["anomaly"]["severity"] == "fixture-anomaly-severity"
        assert all(row["details"]["inference_mode"] == "experimental" for row in events)
        assert all(datetime.fromisoformat(row["timestamp"]) == TIMESTAMP for row in events)
        by_id = {row["event_id"]: row for row in events}
        assert len(by_id) == 3

        history = client.get("/events")
        assert history.status_code == 200
        assert {row["event_id"]: row for row in history.json()} == by_id
        summary = client.get(SUMMARY_PATH)
        assert summary.status_code == 200
        assert summary.json() == {
            "total_events": 3,
            "total_alerts": 2,
            "non_alert_events": 1,
            "alert_rate": 2 / 3,
            "label_distribution": [
                {"category": "BENIGN_FIXTURE", "count": 2},
                {"category": "SIGNAL_FIXTURE", "count": 1},
            ],
            "source_distribution": [{"category": "synthetic_e2e", "count": 3}],
            "timeline": [{"date": "2026-01-02", "total_events": 3, "total_alerts": 2}],
        }

        requests = []

        def dispatch_get(url, *, timeout, params=None):
            assert timeout == 5.0
            assert url in (API_ORIGIN + SUMMARY_PATH, API_ORIGIN + "/events")
            path = url.removeprefix(API_ORIGIN)
            requests.append((path, params))
            return client.get(path, params=params)

        monkeypatch.setattr(httpx, "get", dispatch_get)
        overview = AppTest.from_file(str(APP_PATH), default_timeout=10).run()

        assert not overview.exception
        assert not overview.error
        assert requests == [(SUMMARY_PATH, None), ("/events", {"limit": 10, "offset": 0})]
        assert {metric.label: metric.value for metric in overview.metric} == {
            "Total Events": "3", "Total Alerts": "2", "Non-alert Events": "1", "Alert Rate": "66.7%",
        }
        assert any("not official real-world attack statistics" in item.value for item in overview.caption)
        rows = overview.dataframe[0].value.set_index("event_id")
        assert set(rows.index) == set(by_id)
        assert set(rows["display_mode"]) == {"EXPERIMENTAL (khai báo)"}
        assert set(rows["timestamp"]) == {TIMESTAMP.isoformat()}
        classified = rows.loc[events[1]["event_id"]]
        anomaly = rows.loc[events[2]["event_id"]]
        assert classified["alert"] and anomaly["alert"]
        assert not rows.loc[events[0]["event_id"], "alert"]
        assert classified["confidence"] == 0.8
        assert classified["anomaly_score"] == 1.25
        assert anomaly["anomaly_score"] == 8.5
        assert classified["classification_severity"] == "fixture-label-severity"
        assert anomaly["anomaly_severity"] == "fixture-anomaly-severity"

        # Fail the real summary route; the same app still serves persisted history.
        monkeypatch.setattr(
            api.state.event_repository, "summarize_events",
            Mock(side_effect=DatabaseUnavailable("private SQLite diagnostic")),
        )
        overview.run()
        assert not overview.exception
        assert any("HTTP 503" in item.value for item in overview.error)
        assert all("private SQLite diagnostic" not in item.value for item in overview.error)
        assert not overview.metric
        assert set(overview.dataframe[0].value["event_id"]) == set(by_id)
        assert {row["event_id"]: row for row in client.get("/events").json()} == by_id
        predictor.predict.assert_called_once()
        mock_loader.assert_not_called()
