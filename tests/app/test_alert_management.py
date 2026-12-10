import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.api.main import create_app


APP_PATH = Path(__file__).resolve().parents[2] / "src" / "app" / "main.py"


def event_payload(index, *, alert=True):
    local_time = datetime(2026, 1, 1, 7, tzinfo=timezone(timedelta(hours=7)))
    return {
        "event_id": f"fixture/{index:02}",
        "timestamp": (local_time + timedelta(minutes=index // 2)).isoformat(),
        "source": "synthetic_fixture",
        "predicted_label": "SYNTHETIC",
        "model_name": "fixture",
        "model_version": "test",
        "alert": alert,
        "details": {"index": index},
    }


def open_alerts(monkeypatch):
    app = AppTest.from_file(str(APP_PATH), default_timeout=10)
    mock_loader = Mock(side_effect=AssertionError("Alert Management must only read persisted data"))
    monkeypatch.setattr("src.app.mock_events.load_mock_events", mock_loader)
    app.session_state["dashboard_page"] = "Alert Management"
    app.run()
    assert not app.exception
    mock_loader.assert_not_called()
    return app


@pytest.fixture
def api(tmp_path):
    database = tmp_path / "alerts.sqlite3"
    with TestClient(create_app(database)) as client:
        yield client, database


@pytest.fixture
def alert_requests(api, monkeypatch):
    client, _ = api
    requests = []
    monkeypatch.setenv("WIFI_AI_API_BASE_URL", "http://alerts.test/")

    def get(url, *, params, timeout):
        assert url == "http://alerts.test/events"
        assert timeout == 5.0
        assert params["alert"] is True
        requests.append(params)
        return client.get("/events", params=params)

    monkeypatch.setattr(httpx, "get", get)
    return requests


def test_alerts_page_and_detail_read_sqlite(api, alert_requests, monkeypatch):
    client, database = api
    for index in range(24):
        payload = event_payload(index, alert=index % 2 == 0 or index == 21)
        if index == 22:
            payload["confidence"] = 0.91
        elif index == 21:
            payload["confidence"] = None
        assert client.post("/events", json=payload).status_code == 201
    # Newer non-alert rows outnumber a page and must not consume its slots.
    for index in range(24, 36):
        assert client.post("/events", json=event_payload(index, alert=False)).status_code == 201

    initial = database.read_bytes()
    app = open_alerts(monkeypatch)
    assert alert_requests == [{"limit": 11, "offset": 0, "alert": True}]
    assert "Trạng thái xử lý chưa được theo dõi" in app.caption[0].value
    table = app.dataframe[0].value
    assert table["event_id"].tolist() == [
        "fixture/22", "fixture/21", "fixture/20", "fixture/18", "fixture/16",
        "fixture/14", "fixture/12", "fixture/10", "fixture/08", "fixture/06",
    ]
    assert table["alert"].all()
    assert table.iloc[0]["timestamp"] == "2026-01-01T00:11:00+00:00"
    assert table.iloc[0]["confidence"] == 0.91
    assert app.button[0].disabled

    app.selectbox[1].select("fixture/21").run()
    detail = json.loads(app.json[0].value)
    assert detail == client.get("/events/fixture/21").json()
    assert detail["details"] == {"index": 21}
    assert detail["confidence"] is None

    app.button[1].click().run()
    assert alert_requests[-1] == {"limit": 11, "offset": 10, "alert": True}
    assert app.dataframe[0].value["event_id"].tolist() == ["fixture/04", "fixture/02", "fixture/00"]
    assert not app.json
    assert app.button[1].disabled
    app.button[0].click().run()
    assert alert_requests[-1]["offset"] == 0
    app.button[1].click().run()
    app.selectbox[0].select(25).run()
    assert alert_requests[-1] == {"limit": 26, "offset": 0, "alert": True}
    assert len(app.dataframe[0].value) == 13
    assert not app.exception
    assert database.read_bytes() == initial


@pytest.mark.parametrize("non_alert_count", [0, 1])
def test_no_alerts(api, alert_requests, monkeypatch, non_alert_count):
    client, database = api
    for index in range(non_alert_count):
        assert client.post("/events", json=event_payload(index, alert=False)).status_code == 201
    initial = database.read_bytes()

    app = open_alerts(monkeypatch)
    assert "Không có sự kiện" in app.info[0].value
    assert not app.dataframe
    assert all(button.disabled for button in app.button)
    assert alert_requests == [{"limit": 11, "offset": 0, "alert": True}]
    assert database.read_bytes() == initial


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (httpx.ReadTimeout("private"), "quá thời gian chờ"),
        (httpx.ConnectError("private"), "Không kết nối"),
        (503, "HTTP 503"),
        (b"invalid JSON", "dữ liệu không hợp lệ"),
        ({"events": []}, "dữ liệu không hợp lệ"),
        ([{"alert": True}], "dữ liệu không hợp lệ"),
        ([event_payload(0, alert=False)], "dữ liệu không hợp lệ"),
    ],
)
def test_alerts_report_api_failure(monkeypatch, caplog, failure, message):
    def get(url, **kwargs):
        if isinstance(failure, Exception):
            raise failure
        request = httpx.Request("GET", url)
        if isinstance(failure, int):
            return httpx.Response(failure, content=b"private", request=request)
        if isinstance(failure, bytes):
            return httpx.Response(200, content=failure, request=request)
        return httpx.Response(200, json=failure, request=request)

    monkeypatch.setattr(httpx, "get", get)
    app = open_alerts(monkeypatch)
    assert message in app.error[0].value
    assert "private" not in app.error[0].value
    assert message in caplog.text
    assert "private" not in caplog.text
    assert not app.dataframe
    assert not app.json
