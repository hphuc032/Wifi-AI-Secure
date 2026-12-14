
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.api.main import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_PATH = PROJECT_ROOT / "src" / "app" / "main.py"


@pytest.fixture
def dashboard_api(monkeypatch, tmp_path):
    # Overview makes two sequential reads. Keep both independent of local servers.
    with TestClient(create_app(tmp_path / "dashboard.sqlite3")) as client:
        monkeypatch.setenv("WIFI_AI_API_BASE_URL", str(client.base_url))

        def get(url, *, timeout, params=None):
            return client.get(url, params=params)

        monkeypatch.setattr(httpx, "get", get)
        yield


def test_dashboard_startup(dashboard_api):
    app = AppTest.from_file(
        str(APP_PATH),
        default_timeout=10,
    )
    app.run()

    assert not app.exception
    assert app.title[0].value == "Tổng quan"


def test_dashboard_navigation(dashboard_api):
    app = AppTest.from_file(
        str(APP_PATH),
        default_timeout=10,
    )
    app.run()

    pages = [
        "Tổng quan",
        "AI Detection",
        "Model Evaluation",
        "Attack History",
    ]

    for page in pages:
        app.sidebar.radio[0].set_value(page).run()

        assert not app.exception
        assert app.title[0].value == page
