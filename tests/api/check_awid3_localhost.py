"""Empty database and process evidence only. No access to the private release."""
import os
from pathlib import Path
import secrets

import httpx
from streamlit.testing.v1 import AppTest

from tests.api.check_m2_localhost import free_port, server
from src.api.awid3_replay import database_for


def test_dormant_localhost(tmp_path, monkeypatch):
    port = free_port()
    api = f"http://127.0.0.1:{port}"
    monkeypatch.setenv("WIFI_AI_API_BASE_URL", api)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AWID3_")}
    token = secrets.token_hex(32)
    api_env = dict(env, AWID3_ROOT=str(tmp_path / "no-artifacts"),
                   AWID3_DEMO_DIR=str(tmp_path), AWID3_DEMO_TOKEN=token)
    for task in ("binary", "multiclass"):
        with server(["scripts.awid3_demo", "serve", task, "--port", str(port)],
                    api_env, api + "/health"):
            ui_port = free_port()
            print(f"{task} localhost API={port} UI={ui_port}")
            with server(["streamlit", "run", "src/app/main.py", "--server.address=127.0.0.1",
                         "--server.headless=true", f"--server.port={ui_port}",
                         "--browser.gatherUsageStats=false"], env,
                        f"http://127.0.0.1:{ui_port}/_stcore/health"):
                with httpx.Client(base_url=api, trust_env=False) as client:
                    assert client.get("/dashboard/event-summary").json()["total_events"] == 0
                    response = client.get("/experimental/replays/unknown",
                                          headers={"Authorization": "Bearer " + token})
                    assert response.status_code == 503
                script = Path(__file__).resolve().parents[2] / "src/app/main.py"
                ui = AppTest.from_file(str(script), default_timeout=15).run()
                assert not ui.exception and not ui.error
                assert {m.label: m.value for m in ui.metric}["Total Events"] == "0"
                for page in ("Detection History", "Alert Management"):
                    ui.sidebar.radio[0].set_value(page).run()
                    assert not ui.exception and not ui.error and not ui.dataframe
        database_for(tmp_path, task).unlink()
