"""Opt-in localhost smoke for the disabled M2 profile. No browser assertions."""
from contextlib import contextmanager, closing
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import time

import httpx

HOST = "127.0.0.1"


def free_port():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


@contextmanager
def server(args, env, url):
    child = subprocess.Popen([sys.executable, "-m", *args], env=env)
    try:
        with httpx.Client(trust_env=False, timeout=1) as client:
            for _ in range(100):
                if child.poll() is not None:
                    raise RuntimeError("server exited during startup")
                try:
                    if client.get(url).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
            else:
                raise TimeoutError("server startup")
        yield
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=10)


def test_blocked_restart(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    token = secrets.token_hex(32)
    database = tmp_path / "smoke.db"
    api_port = free_port()
    api = f"http://{HOST}:{api_port}"
    monkeypatch.setenv("WIFI_AI_API_BASE_URL", api)
    monkeypatch.setenv("NO_PROXY", HOST)
    headers = {"Content-Type": "text/csv", "Idempotency-Key": secrets.token_hex(16),
               "X-Replay-Manifest": "{}"}
    for task in ("binary", "multiclass"):
        env = dict(os.environ, M2_SMOKE_TOKEN=token, M2_SMOKE_TASK=task,
                   WIFI_AI_SQLITE_PATH=str(database))
        with server(["tests.api.check_m2_localhost", str(api_port)], env, api + "/health"):
            ui_port = free_port()
            print(f"{task} API={api_port} UI={ui_port}")
            with server(["streamlit", "run", "src/app/main.py", "--server.address", HOST,
                         "--server.port", str(ui_port), "--server.headless=true",
                         "--browser.gatherUsageStats=false"],
                        dict(os.environ, WIFI_AI_API_BASE_URL=api),
                        f"http://{HOST}:{ui_port}/_stcore/health"):
                with httpx.Client(base_url=api, trust_env=False) as client:
                    url = "/experimental/replays"
                    assert client.post(url, headers=headers, content=b"x").status_code == 401
                    auth = headers | {"Authorization": f"Bearer {token}"}
                    assert client.post(url, headers=auth, content=b"x" * (2**20 + 1)).status_code == 413
                    for _ in range(2):
                        assert client.post(url, headers=auth, content=b"x").status_code == 503
                    assert client.get("/dashboard/event-summary").json()["total_events"] == 0
                script = Path(__file__).resolve().parents[2] / "src/app/main.py"
                ui = AppTest.from_file(str(script), default_timeout=15).run()
                assert not ui.exception and not ui.error
                assert {m.label: m.value for m in ui.metric}["Total Events"] == "0"
                for page in ("Detection History", "Alert Management"):
                    ui.sidebar.radio[0].set_value(page).run()
                    assert not ui.exception and not ui.error and not ui.dataframe
        with closing(sqlite3.connect(database)) as db:
            assert db.execute("SELECT COUNT(*) FROM detection_events").fetchone() == (0,)
            assert db.execute("SELECT COUNT(*) FROM replay_runs").fetchone() == (0,)
    database.unlink()


if __name__ == "__main__":
    import uvicorn
    from src.api.main import create_app
    from src.api.m2_adapter import M2RuntimeConfig

    config = M2RuntimeConfig(Path(os.environ["M2_ROOT"]), os.environ["M2_SMOKE_TASK"])
    app = create_app(experimental_inference_token=os.environ["M2_SMOKE_TOKEN"],
                     experimental_replay_runtime=config)
    uvicorn.run(app, host=HOST, port=int(sys.argv[1]), access_log=False)
