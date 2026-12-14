
from pathlib import Path
from unittest.mock import Mock, call

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.api.main import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_PATH = PROJECT_ROOT / "src" / "app" / "main.py"
ORIGIN = "http://dashboard.test:18761"
SUMMARY = ORIGIN + "/dashboard/event-summary"
EVENTS = ORIGIN + "/events"
OVERVIEW = [
    call(SUMMARY, timeout=5.0),
    call(EVENTS, params={"limit": 10, "offset": 0}, timeout=5.0),
]
HISTORY = [call(EVENTS, params={"limit": 11, "offset": 0}, timeout=5.0)]


@pytest.fixture
def dashboard_api(monkeypatch, tmp_path):
    # Overview makes two sequential reads. Keep both independent of local servers.
    with TestClient(create_app(tmp_path / "dashboard.sqlite3"), base_url=ORIGIN) as client:
        monkeypatch.setenv("WIFI_AI_API_BASE_URL", ORIGIN)
        dispatch = Mock(wraps=client.get)

        def get(url, *, timeout=None, params=None):
            assert url in (SUMMARY, EVENTS), "Unexpected Dashboard URL"
            assert timeout == 5.0, "Unexpected timeout"
            if url == SUMMARY:
                assert params is None, "Unexpected summary query"
            else:
                # Overview reads ten rows. History requests one extra for pagination.
                assert type(params) is dict and set(params) == {"limit", "offset"}
                assert all(type(value) is int for value in params.values())
                assert params["limit"] in (10, 11) and params["offset"] == 0
            return dispatch(url.removeprefix(ORIGIN), params=params)

        intercepted = Mock(side_effect=get)
        monkeypatch.setattr(httpx, "get", intercepted)
        yield intercepted, dispatch


@pytest.mark.parametrize("url,params,timeout", [
    ("https://dashboard.test:18761/events", {"limit": 10, "offset": 0}, 5.0),
    ("http://other.test:18761/events", {"limit": 10, "offset": 0}, 5.0),
    ("http://dashboard.test:18762/events", {"limit": 10, "offset": 0}, 5.0),
    (ORIGIN + "/health", None, 5.0),
    (SUMMARY, None, 6.0),
    (SUMMARY, {"limit": 10}, 5.0),
    (EVENTS, {"limit": 10, "offset": 1}, 5.0),
    (EVENTS, {"limit": 10, "offset": 0, "alert": True}, 5.0),
    (EVENTS + "?limit=10", {"limit": 10, "offset": 0}, 5.0),
])
def test_dashboard_rejects_before_dispatch(dashboard_api, url, params, timeout):
    intercepted, dispatch = dashboard_api
    with pytest.raises(AssertionError):
        httpx.get(url, params=params, timeout=timeout)
    intercepted.assert_called_once_with(url, params=params, timeout=timeout)
    dispatch.assert_not_called()


def test_dashboard_startup(dashboard_api):
    app = AppTest.from_file(
        str(APP_PATH),
        default_timeout=10,
    )
    app.run()

    assert not app.exception
    assert app.title[0].value == "Tổng quan"
    intercepted, dispatch = dashboard_api
    assert intercepted.call_args_list == OVERVIEW
    assert dispatch.call_args_list == [
        call("/dashboard/event-summary", params=None),
        call("/events", params={"limit": 10, "offset": 0}),
    ]


def test_dashboard_navigation(dashboard_api):
    app = AppTest.from_file(
        str(APP_PATH),
        default_timeout=10,
    )
    app.run()

    intercepted, _ = dashboard_api
    assert intercepted.call_args_list == OVERVIEW
    pages = [
        "Tổng quan",
        "AI Detection",
        "Model Evaluation",
        "Attack History",
    ]

    for page, expected in zip(pages, [OVERVIEW, HISTORY, [], HISTORY], strict=True):
        start = intercepted.call_count
        app.sidebar.radio[0].set_value(page).run()

        assert not app.exception
        assert app.title[0].value == page
        assert intercepted.call_args_list[start:] == expected
