from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from src.app import dashboard_metrics, mock_events


APP_PATH = Path(__file__).resolve().parents[2] / "src/app/main.py"
SUMMARY_URL = "http://dashboard.test/dashboard/event-summary"
EMPTY = {
    "total_events": 0, "total_alerts": 0, "non_alert_events": 0, "alert_rate": None,
    "label_distribution": [], "source_distribution": [], "timeline": [],
}
SUMMARY = {
    "total_events": 120, "total_alerts": 30, "non_alert_events": 90, "alert_rate": 0.25,
    "label_distribution": [{"category": "Fixture A", "count": 90}, {"category": "Fixture B", "count": 30}],
    "source_distribution": [
        {"category": "experimental", "count": 80},
        {"category": "synthetic_mock", "count": 25},
        {"category": "unknown", "count": 15},
    ],
    "timeline": [
        {"date": "2026-01-01", "total_events": 100, "total_alerts": 20},
        {"date": "2026-01-03", "total_events": 20, "total_alerts": 10},
    ],
}


@pytest.fixture
def overview(monkeypatch):
    monkeypatch.setenv("WIFI_AI_API_BASE_URL", "http://dashboard.test/")
    calls = []
    charts = Mock()
    mock_loader = Mock(wraps=mock_events.load_mock_events)
    monkeypatch.setattr(dashboard_metrics.st, "plotly_chart", charts)
    monkeypatch.setattr(mock_events, "load_mock_events", mock_loader)

    def run(*, payload=SUMMARY, failure=None, mock=False):
        def get(url, *, timeout, params=None):
            assert timeout == 5.0
            calls.append(url)
            request = httpx.Request("GET", url)
            if url == SUMMARY_URL:
                assert params is None
                if isinstance(failure, Exception):
                    raise failure
                if failure is not None:
                    return httpx.Response(failure, text="private diagnostic", request=request)
                return httpx.Response(200, json=payload, request=request)
            assert url == "http://dashboard.test/events"
            assert params == {"limit": 10, "offset": 0}
            return httpx.Response(200, json=[], request=request)

        monkeypatch.setattr(httpx, "get", get)
        app = AppTest.from_file(str(APP_PATH), default_timeout=10)
        if mock:
            app.session_state["dashboard_source"] = "MOCK / DEMO"
        app.run()
        assert not app.exception
        return app, calls, charts, mock_loader

    return run


def test_persisted_kpis_and_charts_use_summary_not_paginated_events(overview):
    app, calls, charts, mock_loader = overview()
    assert calls == [SUMMARY_URL, "http://dashboard.test/events"]
    mock_loader.assert_not_called()
    assert {metric.label: metric.value for metric in app.metric} == {
        "Total Events": "120", "Total Alerts": "30", "Non-alert Events": "90", "Alert Rate": "25.0%",
    }
    assert any("not official real-world attack statistics" in item.value for item in app.caption)
    assert charts.call_count == 3
    label, source, timeline = [call.args[0] for call in charts.call_args_list]
    for chart, entries in ((label, SUMMARY["label_distribution"]), (source, SUMMARY["source_distribution"])):
        assert chart.data[0].type == "bar"
        assert list(chart.data[0].x) == [item["category"] for item in entries]
        assert list(chart.data[0].y) == [item["count"] for item in entries]
    assert [trace.name for trace in timeline.data] == ["Total Events", "Total Alerts"]
    assert all(trace.mode == "lines+markers" for trace in timeline.data)
    assert all(list(trace.x) == ["2026-01-01", "2026-01-03"] for trace in timeline.data)
    assert [list(trace.y) for trace in timeline.data] == [[100, 20], [20, 10]]


def test_empty_summary_displays_zero_counts_and_undefined_rate(overview):
    app, _, charts, mock_loader = overview(payload=EMPTY)
    assert [metric.value for metric in app.metric] == ["0", "0", "0", "—"]
    assert any("Chưa có sự kiện đã lưu để thống kê" in item.value for item in app.info)
    charts.assert_not_called()
    mock_loader.assert_not_called()


@pytest.mark.parametrize(("failure", "payload", "message"), [
    (503, SUMMARY, "HTTP 503"),
    (httpx.ReadTimeout("private diagnostic"), SUMMARY, "quá thời gian chờ"),
    (httpx.ConnectError("private diagnostic"), SUMMARY, "Không kết nối"),
    (None, {"total_events": -1}, "dữ liệu không hợp lệ"),
])
def test_summary_failure_does_not_fall_back_to_mock(overview, failure, payload, message):
    app, _, charts, mock_loader = overview(payload=payload, failure=failure)
    assert message in app.error[0].value
    assert "private diagnostic" not in app.error[0].value
    assert not app.metric
    charts.assert_not_called()
    mock_loader.assert_not_called()


def test_mock_mode_does_not_call_persisted_api(overview):
    app, calls, charts, mock_loader = overview(mock=True)
    assert calls == []
    mock_loader.assert_called_once()
    charts.assert_not_called()
    assert any("MOCK / DEMO" in item.value for item in app.info)
    assert {metric.label: metric.value for metric in app.metric} == {
        "Tổng số sự kiện": "6", "Cảnh báo": "2",
    }
