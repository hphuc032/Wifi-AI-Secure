"""Local desktop supervisor. Keep reference replay separate from desktop CSV experiments."""
import contextlib
import ctypes
from ctypes import wintypes
import hashlib
import io
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
stop = threading.Event()


def signal(message):
    print("P2D " + message, flush=True)


def watch():
    # A blocking CRT read on stdin can deadlock native module initialization.
    # Inspect only the launcher pipe, without taking a Python or CRT stream lock.
    import msvcrt

    try:
        pipe = msvcrt.get_osfhandle(sys.stdin.fileno())
        peek = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
        peek.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                         ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        peek.restype = wintypes.BOOL
        available = wintypes.DWORD()
        while peek(pipe, None, 0, None, ctypes.byref(available), None):
            if available.value or stop.wait(0.15):
                return
    finally:
        # A closed pipe, lost parent or invalid handle ends the session.
        stop.set()


def bound_socket():
    sock = socket.socket()
    sock.bind((HOST, 0))
    return sock


def healthy(url):
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with client.open(url, timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def private_app(archive, session, task, token):
    from src.api.awid3_preflight import ZIP_DIGEST, verify_delivery
    from src.api.awid3_adapter import AWID3Verifier
    from src.api.awid3_replay import create_local_app

    # No extraction or model access until exact delivery bytes match the registry.
    with archive.open("rb") as f:
        data = f.read((4 << 20) + 1)
    if len(data) > 4 << 20 or hashlib.sha256(data).hexdigest() != ZIP_DIGEST:
        raise ValueError("unapproved package")
    root = session / "export"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(root)
    verify_delivery(archive, root)
    AWID3Verifier(root, task).qualify()
    return create_local_app(root, session, task, token)


def serve(app, session, task, token):
    import uvicorn

    with bound_socket() as sock:
        port = sock.getsockname()[1]
        api = f"http://{HOST}:{port}"
        server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=port,
                                proxy_headers=False, access_log=False, log_config=None))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        ui = None
        try:
            for _ in range(300):
                if stop.wait(0.1):
                    return
                if server.started and healthy(api + "/health"):
                    break
                if not thread.is_alive():
                    raise RuntimeError("API startup failed")
            else:
                raise TimeoutError("API timeout")
            if app.state.database_startup_error:
                raise RuntimeError("database unavailable")
            if task != "web":
                from scripts.awid3_demo import replay
                if app.state.replay_execution is None:
                    raise RuntimeError("replay unavailable")
                for mode in ("raw", "prepared"):
                    if stop.is_set():
                        return
                    signal(mode.upper())
                    replay(session / "export", task, mode, token, port)
            with bound_socket() as reservation:
                ui_port = reservation.getsockname()[1]
            address = f"http://{HOST}:{ui_port}"
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(("AWID3_", "WIFI_AI_", "STREAMLIT_", "P2D_"))}
            env.update(WIFI_AI_API_BASE_URL=api, NO_PROXY=HOST + ",localhost",
                       STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
            if task != "web":
                env.update(P2D_OFFLINE_TASK=task, P2D_OFFLINE_ROOT=str(session / "export"))
            ui = subprocess.Popen([
                sys.executable, "-B", "-m", "streamlit", "run", str(ROOT / "src/app/main.py"),
                "--server.address=" + HOST, "--server.port=" + str(ui_port),
                "--server.headless=true", "--server.fileWatcherType=none",
                "--browser.gatherUsageStats=false", "--browser.serverAddress=" + HOST,
                "--server.enableCORS=true", "--server.enableXsrfProtection=true",
            ], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            for _ in range(450):
                if stop.wait(.1):
                    return
                if ui.poll() is not None:
                    raise RuntimeError("UI startup failed")
                if healthy(address + "/_stcore/health"):
                    signal("READY " + address)
                    break
            else:
                raise TimeoutError("UI timeout")
            while not stop.wait(.5):
                if ui.poll() is not None or not thread.is_alive():
                    raise RuntimeError("service stopped")
        finally:
            if ui is not None and ui.poll() is None:
                ui.terminate()
                ui.wait(timeout=10)
            server.should_exit = True
            thread.join(timeout=15)


def main():
    task = sys.argv[1]
    if task not in ("web", "binary", "multiclass"):
        raise ValueError("unknown profile")
    threading.Thread(target=watch, daemon=True).start()
    base = Path(os.environ["LOCALAPPDATA"]) / "WiFi-AI Secure P2D" / "Data"
    base.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    with tempfile.TemporaryDirectory(prefix="session-", dir=base) as folder:
        session = Path(folder)
        if task == "web":
            from src.api.main import create_app
            app = create_app(base / "events.sqlite3")
        else:
            signal("VERIFY")
            app = private_app(Path(os.environ.pop("P2D_ARCHIVE")), session, task, token)
        if not stop.is_set():
            serve(app, session, task, token)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        signal("ERROR " + type(exc).__name__)
        sys.exit(1)
