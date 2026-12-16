"""Test a staged or installed copy in a new private data directory."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import urllib.request


def run(root):
    with tempfile.TemporaryDirectory() as local:
        env = dict(os.environ, LOCALAPPDATA=local, PATH=os.environ["SystemRoot"] + r"\System32")
        py = root / "runtime/python.exe"
        env["P2D_ARCHIVE"] = str(root / "p2d.py")
        invalid = subprocess.run([py, "-B", "-m", "p2d", "binary"], cwd=root, env=env,
                                 input=b"", capture_output=True, timeout=100)
        assert invalid.returncode == 1 and b"P2D ERROR ValueError" in invalid.stdout, invalid.stdout
        with subprocess.Popen([py, "-B", "-u", "-m", "p2d", "web"], cwd=root,
                              env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as proc:
            try:
                line = proc.stdout.readline().strip()
                assert line.startswith("P2D READY http://127.0.0.1:"), line
                address = line.split()[-1]
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(address) as r:
                    assert r.status == 200 and b"streamlit" in r.read().lower()
                print("Dashboard HTTP OK", flush=True)
            finally:
                proc.stdin.close()
                assert proc.wait(timeout=30) == 0
        data = Path(local) / "WiFi-AI Secure P2D/Data"
        assert (data / "events.sqlite3").is_file()
        assert not list(data.glob("session-*"))
        print("Invalid package denied, database created, shutdown and cleanup OK")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
