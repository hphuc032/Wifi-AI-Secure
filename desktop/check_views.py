"""Run with the packaged interpreter, using isolated SQLite and loopback."""
import os
import tempfile
import threading
import time
import tomllib
from pathlib import Path

import uvicorn
from streamlit.testing.v1 import AppTest
from src.api.main import create_app
from p2d import ROOT, bound_socket


def check():
    theme = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    assert theme["base"] == "dark" and theme["backgroundColor"] == "#0B1120"
    assert theme["sidebar"]["backgroundColor"] == "#101A2B"
    assert (ROOT / "src/app/dashboard.css").stat().st_size > 0
    assert "WiFi-AI Secure P2D  ·  v0.3.0" in (ROOT / "src/app/design.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as folder, bound_socket() as sock:
        port = sock.getsockname()[1]
        os.environ["WIFI_AI_API_BASE_URL"] = f"http://127.0.0.1:{port}"
        os.environ["NO_PROXY"] = "127.0.0.1"
        app = create_app(Path(folder) / "check.sqlite3")
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port,
                                               log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.1)
            assert server.started and not app.state.database_startup_error
            test = AppTest.from_file(str(ROOT / "src/app/main.py"), default_timeout=60).run()
            assert not test.exception and len(test.radio[0].options) == 8
            views = 0
            for page in test.radio[0].options:
                test.radio[0].set_value(page).run()
                assert not test.exception and not test.error, page
                views += 1
                if len(test.radio) == 2:
                    for option in test.radio[1].options:
                        test.radio[1].set_value(option).run()
                        assert not test.exception and not test.error, option
            print("Eight desktop pages and available source modes verified:", views)
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    check()
