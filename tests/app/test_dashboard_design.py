from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from src.app import design, history, mock_events
from src.app.mock_events import load_mock_events


def test_recent_alerts_count_only_flagged_events_and_escape_labels(monkeypatch):
    html = Mock()
    monkeypatch.setattr(design.st, "html", html)
    events = load_mock_events()
    events[1] = events[1].model_copy(update={"predicted_label": "<img src=x>"})
    design.alert_breakdown(events)
    markup = html.call_args.args[0]
    assert "<strong>2<small>" in markup
    assert "&lt;img src=x&gt;" in markup and "<img" not in markup
    assert "MOCK_SIGNAL<b>1</b>" in markup
    assert "MOCK_BASELINE" not in markup


def test_no_alerts_in_window(monkeypatch):
    info = Mock()
    monkeypatch.setattr(design.st, "info", info)
    design.alert_breakdown([e for e in load_mock_events() if not e.alert])
    info.assert_called_once()


def test_navigation_and_refresh_preserve_demo_source():
    app = AppTest.from_file(str(Path(__file__).parents[2] / "src/app/main.py"), default_timeout=10)
    app.session_state["dashboard_source"] = "MOCK / DEMO"
    app.run()
    assert not app.exception
    assert tuple(app.sidebar.radio[0].options) == design.PAGES
    app.button[0].click().run()
    assert not app.exception
    assert app.sidebar.radio[1].value == "MOCK / DEMO"
    assert app.metric[0].value == str(len(load_mock_events()))


APP = str(Path(__file__).parents[2] / "src/app/main.py")


@pytest.mark.parametrize("search", [True, False], ids=["quick-search", "view-all"])
def test_history_shortcuts_reset_filters_and_page(monkeypatch, search):
    events = load_mock_events()
    page = Mock(return_value=events)
    monkeypatch.setattr(history, "fetch_history_page", page)
    monkeypatch.setattr("src.app.dashboard_metrics.render_persisted_metrics", lambda: None)
    app = AppTest.from_file(APP, default_timeout=10)
    app.session_state["quick_label"] = "OLD_LABEL"
    app.run()
    assert not app.exception
    label = "MOCK_SIGNAL" if search else None
    # Keep the target filter tuple unchanged so the history view cannot mask
    # a missing page reset in the callback.
    app.session_state["history_filters"] = (label, None, 10)
    app.session_state["history_page"] = 3
    app.session_state["history_alert"] = "Có cảnh báo"
    app.session_state["history_label"] = "OLD_LABEL"
    page.return_value = [e for e in events if label is None or e.predicted_label == label]
    if search:
        app.text_input(key="quick_label").set_value(label).run()
    else:
        next(b for b in app.button if b.label == "Xem tất cả →").click().run()
    assert not app.exception
    assert app.title[0].value == "Detection History"
    assert app.text_input(key="history_label").value == (label or "")
    assert app.selectbox(key="history_alert").value == "Tất cả"
    assert app.session_state["history_page"] == 0
    page.assert_called_with(11, 0, label, None)
    assert len(app.dataframe[0].value) == (3 if search else 6)
    app.sidebar.radio[0].set_value("Tổng quan").run()
    assert app.sidebar.radio[1].value == "Dữ liệu đã lưu"


@pytest.mark.parametrize("source", ["MOCK / DEMO", "Dữ liệu đã lưu"])
def test_notification_destination_keeps_overview_source(monkeypatch, source):
    app = AppTest.from_file(APP, default_timeout=10)
    app.session_state["dashboard_source"] = source
    with monkeypatch.context() as patch:
        patch.setattr(design.st, "session_state", app.session_state)
        design._alerts()
    fetch = Mock(return_value=[])
    monkeypatch.setattr("src.app.alerts.fetch_history_page", fetch)
    app.run()
    assert not app.exception
    assert app.title[0].value == "Alert Management"
    fetch.assert_called_once_with(11, 0, None, True)
    assert app.session_state["dashboard_source"] == source


def test_persisted_api_failure_never_loads_mock(monkeypatch):
    mock_loader = Mock(side_effect=AssertionError("unexpected fallback"))
    monkeypatch.setattr(mock_events, "load_mock_events", mock_loader)
    monkeypatch.setattr(httpx, "get", Mock(side_effect=httpx.ConnectError("private diagnostic")))
    app = AppTest.from_file(APP, default_timeout=10).run()
    assert not app.exception
    assert len(app.error) == 2
    assert all("private diagnostic" not in e.value for e in app.error)
    assert not app.dataframe and not app.metric
    assert app.sidebar.radio[1].value == "Dữ liệu đã lưu"
    mock_loader.assert_not_called()
