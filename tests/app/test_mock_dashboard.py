import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.app import mock_events


APP_PATH = Path(__file__).resolve().parents[2] / "src" / "app" / "main.py"


def open_mock_overview():
    app = AppTest.from_file(str(APP_PATH), default_timeout=10)
    app.session_state["dashboard_source"] = "MOCK / DEMO"
    return app.run()


def test_overview_displays_mock_summary_and_recent_events():
    app = open_mock_overview()

    assert not app.exception
    assert any("MOCK / DEMO" in notice.value for notice in app.info)
    assert {metric.label: metric.value for metric in app.metric} == {
        "Tổng số sự kiện": "6",
        "Cảnh báo": "2",
    }
    label_chart, timeline_chart = app.get("vega_lite_chart")
    assert json.loads(label_chart.proto.spec)["mark"]["type"] == "bar"
    timeline_spec = json.loads(timeline_chart.proto.spec)
    assert timeline_spec["mark"]["type"] == "line"
    assert timeline_spec["encoding"]["x"]["scale"]["type"] == "utc"

    recent = app.dataframe[0].value
    assert len(recent) == 6
    assert set(recent["source"]) == {"synthetic_mock"}
    assert recent["timestamp"].is_monotonic_decreasing
    assert recent["alert"].sum() == 2

    for page in ("AI Detection", "Model Evaluation", "Attack History"):
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception
        assert app.title[0].value == page
        assert not app.metric

    app.sidebar.radio[0].set_value("Tổng quan").run()
    assert not app.exception
    assert len(app.metric) == 2


def test_mock_overview_handles_empty_events(monkeypatch):
    monkeypatch.setattr(mock_events, "load_mock_events", lambda: [])
    app = open_mock_overview()

    assert not app.exception
    assert [metric.value for metric in app.metric] == ["0", "0"]
    assert any("Chưa có sự kiện mock" in notice.value for notice in app.info)
    assert not app.get("vega_lite_chart")
    assert not app.dataframe
