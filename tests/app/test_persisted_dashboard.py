from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.api.main import create_app
from src.api.schemas import DetectionEvent
from src.app import dashboard_metrics, event_table


APP_PATH = Path(__file__).resolve().parents[2] / "src/app/main.py"
SELECTOR_PAGES = ("Tổng quan", "AI Detection", "Attack History")
PERSISTED_EVENT = {
    "event_id": "experimental/fixture",
    "timestamp": "2026-01-01T07:00:00+07:00",
    "source": "fixture",
    "predicted_label": "FIXTURE_ATTACK",
    "confidence": 0.75,
    "model_name": "fixture-model",
    "model_version": "test",
    "alert": True,
    "details": {
        "inference_mode": "experimental",
        "anomaly_score": 2.5,
        "classification": {"severity": "fixture-label-severity"},
        "anomaly": {"severity": "fixture-anomaly-severity"},
    },
}


def open_dashboard(page):
    app = AppTest.from_file(str(APP_PATH), default_timeout=10)
    app.session_state["dashboard_page"] = page
    return app.run()


@pytest.mark.parametrize(
    "page", (*SELECTOR_PAGES, "Model Evaluation", "Detection History", "Alert Management")
)
def test_source_selector_only_on_supported_pages(monkeypatch, page):
    monkeypatch.setattr(dashboard_metrics, "render_persisted_metrics", lambda: None)
    monkeypatch.setattr("src.app.history.fetch_history_page", lambda *args: [])
    monkeypatch.setattr("src.app.alerts.fetch_history_page", lambda *args: [])
    app = open_dashboard(page)
    assert not app.exception
    assert any(widget.label == "Nguồn hiển thị" for widget in app.sidebar.radio) == (
        page in SELECTOR_PAGES
    )


@pytest.mark.parametrize("page", SELECTOR_PAGES)
def test_dashboard_reads_persisted_sqlite_event(monkeypatch, tmp_path, page):
    with TestClient(create_app(tmp_path / "dashboard.sqlite3")) as api:
        assert api.post("/events", json=PERSISTED_EVENT).status_code == 201
        requests = []

        def get(url, *, timeout, params=None):
            assert timeout == 5.0
            if url.endswith("/dashboard/event-summary"):
                assert page == "Tổng quan"
                return api.get("/dashboard/event-summary")
            assert url.endswith("/events")
            requests.append(params)
            return api.get("/events", params=params)

        monkeypatch.setattr(httpx, "get", get)
        app = open_dashboard(page)
        assert not app.exception
        assert requests == [{"limit": 10 if page == "Tổng quan" else 11, "offset": 0}]
        row = app.dataframe[0].value.iloc[0]
        assert row["event_id"] == PERSISTED_EVENT["event_id"]
        assert row["timestamp"] == "2026-01-01T00:00:00+00:00"
        assert row["confidence"] == 0.75
        assert row["anomaly_score"] == 2.5
        assert row["classification_severity"] == "fixture-label-severity"
        assert row["anomaly_severity"] == "fixture-anomaly-severity"
        assert row["display_mode"] == "EXPERIMENTAL (khai báo)"
        if page == "Tổng quan":
            assert {metric.label: metric.value for metric in app.metric}["Total Events"] == "1"
        else:
            assert not app.metric

        if page != "Tổng quan":
            app.text_input[0].set_value("FIXTURE_ATTACK")
            app.selectbox[0].select("Có cảnh báo").run()
            assert requests[-1] == {
                "limit": 11, "offset": 0, "predicted_label": "FIXTURE_ATTACK", "alert": True
            }


def test_mock_selection_survives_visiting_persisted_only_page(monkeypatch):
    monkeypatch.setattr(dashboard_metrics, "render_persisted_metrics", lambda: None)
    fetch = Mock(return_value=[])
    monkeypatch.setattr("src.app.history.fetch_history_page", fetch)
    app = open_dashboard("Tổng quan")
    app.sidebar.radio[1].set_value("MOCK / DEMO").run()
    assert any("MOCK / DEMO" in notice.value for notice in app.info)
    assert fetch.call_count == 1

    app.sidebar.radio[0].set_value("Detection History").run()
    assert len(app.sidebar.radio) == 1
    assert fetch.call_args.args == (11, 0, None, None)

    app.sidebar.radio[0].set_value("Tổng quan").run()
    assert app.sidebar.radio[1].value == "MOCK / DEMO"
    assert any("MOCK / DEMO" in notice.value for notice in app.info)
    assert fetch.call_count == 2


def test_persisted_overview_reports_api_error_without_mock_fallback(monkeypatch):
    def get(*args, **kwargs):
        raise httpx.ReadTimeout("private diagnostic")

    monkeypatch.setattr(httpx, "get", get)
    app = open_dashboard("Tổng quan")
    assert not app.exception
    assert "quá thời gian chờ" in app.error[0].value
    assert "private diagnostic" not in app.error[0].value
    assert not app.dataframe
    assert not app.metric


@pytest.mark.parametrize("score", [float("nan"), float("inf"), float("-inf"), True, "2.5"])
def test_invalid_anomaly_score_is_hidden_without_mutating_event(monkeypatch, score):
    event = DetectionEvent.model_validate(PERSISTED_EVENT)
    details = event.details | {"anomaly_score": score}
    event = event.model_copy(update={"details": details})
    dataframe = Mock()
    monkeypatch.setattr(event_table.st, "dataframe", dataframe)

    event_table.render_event_table([event], persisted=True)

    row = dataframe.call_args.args[0][0]
    assert row["anomaly_score"] is None
    assert row["confidence"] == event.confidence == 0.75
    assert event.details is details
    assert event.details["anomaly_score"] is score
