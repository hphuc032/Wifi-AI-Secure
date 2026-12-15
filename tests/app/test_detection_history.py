import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.api.main import create_app


APP_PATH = Path(__file__).resolve().parents[2] / "src" / "app" / "main.py"
LABEL = "MOCK & Wi-Fi/α"


def synthetic_event(index: int) -> dict:
    return {
        "event_id": f"fixture/{index}",
        "timestamp": (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=index)).isoformat(),
        "source": "synthetic_mock",
        "predicted_label": LABEL if index % 2 == 0 else "MOCK_OTHER",
        "confidence": None,
        "model_name": "fixture",
        "model_version": "test",
        "alert": index % 4 == 0,
        "details": {"fixture_index": index},
    }


@pytest.fixture
def api(tmp_path):
    with TestClient(create_app(tmp_path / "history.sqlite3")) as client:
        yield client


def seed(api, count):
    for index in reversed(range(count)):
        assert api.post("/events", json=synthetic_event(index)).status_code == 201


def open_history() -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10)
    app.session_state["dashboard_page"] = "Detection History"
    app.run()
    assert not app.exception
    return app


@pytest.fixture
def history_requests(api, monkeypatch):
    requests = []
    monkeypatch.setenv("WIFI_AI_API_BASE_URL", "http://history.test/")

    def get(url, *, params, timeout):
        assert url == "http://history.test/events"
        assert timeout == 5.0
        requests.append(params)
        return api.get("/events", params=params)

    monkeypatch.setattr(httpx, "get", get)
    return requests


def test_history_pagination_filters_and_detail(api, history_requests):
    seed(api, 23)
    initial = api.get("/events").json()
    app = open_history()
    assert history_requests == [{"limit": 11, "offset": 0}]
    assert "Dữ liệu đã lưu" in app.info[0].value
    assert "MOCK / DEMO" in app.info[0].value
    assert app.button[0].disabled
    assert app.dataframe[0].value["event_id"].tolist() == [
        f"fixture/{index}" for index in range(22, 12, -1)
    ]

    app.button[1].click().run()
    assert history_requests[-1]["offset"] == 10
    app.button[1].click().run()
    assert app.button[1].disabled
    assert app.dataframe[0].value["event_id"].tolist() == ["fixture/2", "fixture/1", "fixture/0"]
    app.selectbox[2].select("fixture/2").run()
    detail = json.loads(app.json[0].value)
    assert detail["details"] == {"fixture_index": 2}
    assert detail["source"] == "synthetic_mock"
    assert detail["confidence"] is None
    assert detail["alert"] is False

    app.button[0].click().run()
    assert history_requests[-1]["offset"] == 10
    app.text_input[0].set_value(LABEL)
    app.selectbox[0].select("Không có cảnh báo").run()
    assert history_requests[-1] == {
        "limit": 11, "offset": 0, "predicted_label": LABEL, "alert": False
    }
    table = app.dataframe[0].value
    assert table["event_id"].tolist() == [f"fixture/{index}" for index in range(22, 0, -4)]
    assert not table["alert"].any()
    app.selectbox[1].select(25).run()
    assert history_requests[-1]["limit"] == 26
    app.text_input[0].set_value("UNKNOWN").run()
    assert any("khớp bộ lọc" in notice.value for notice in app.info)
    assert not app.dataframe
    assert not app.exception
    assert api.get("/events").json() == initial


def test_history_empty_database(api, history_requests):
    app = open_history()
    assert any("cơ sở dữ liệu" in notice.value for notice in app.info)
    assert not app.dataframe
    assert all(button.disabled for button in app.button)
    assert history_requests == [{"limit": 11, "offset": 0}]
    assert api.get("/events").json() == []


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (httpx.ReadTimeout("internal"), "quá thời gian chờ"),
        (httpx.ConnectError("internal"), "Không kết nối"),
        (503, "HTTP 503"),
        (b"invalid JSON", "dữ liệu không hợp lệ"),
        (b'{"events":[]}', "dữ liệu không hợp lệ"),
        (b'[{"event_id":"incomplete"}]', "dữ liệu không hợp lệ"),
    ],
)
def test_history_reports_api_failures(monkeypatch, failure, message):
    def get(url, **kwargs):
        if isinstance(failure, Exception):
            raise failure
        request = httpx.Request("GET", url)
        if isinstance(failure, int):
            return httpx.Response(failure, content=b"internal", request=request)
        return httpx.Response(200, content=failure, request=request)

    monkeypatch.setattr(httpx, "get", get)
    app = open_history()
    assert message in app.error[0].value
    assert "internal" not in app.error[0].value
    assert not app.dataframe


def test_api_filters_before_paging(api):
    seed(api, 12)
    response = api.get("/events", params={
        "predicted_label": LABEL, "alert": True, "limit": 1, "offset": 1,
    })
    assert response.status_code == 200
    assert [event["event_id"] for event in response.json()] == ["fixture/4"]
    assert api.get("/events", params={"predicted_label": LABEL.lower()}).json() == []
    assert api.get("/events", params={"predicted_label": "' OR 1=1 --"}).json() == []


@pytest.mark.parametrize("params", [{"predicted_label": " "}, {"alert": "unknown"}])
def test_api_rejects_invalid_filters(api, params):
    assert api.get("/events", params=params).status_code == 422
