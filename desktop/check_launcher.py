"""Exercise the real Windows launcher with an open control pipe and a deadline."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def check(root, archive):
    exe = root / "WiFi-AI Secure P2D.exe"
    cases = [("web", None, 0), ("binary", root / "p2d.py", 1)]
    if archive is not None:
        cases.extend([("binary", archive, 0), ("multiclass", archive, 0)])
    for mode, package, expected in cases:
        with tempfile.TemporaryDirectory(prefix="P2D-launch-") as folder:
            env = dict(os.environ, LOCALAPPDATA=folder)
            env.pop("P2D_ARCHIVE", None)
            if package:
                env["P2D_ARCHIVE"] = str(package)
            result = subprocess.run([exe, "--check", mode], cwd=root, env=env,
                                    timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode != expected:
                raise RuntimeError(f"{mode}: expected {expected}, got {result.returncode}")
            data = Path(folder) / "WiFi-AI Secure P2D" / "Data"
            if not data.is_dir() or list(data.glob("session-*")):
                raise RuntimeError(f"{mode}: session cleanup or startup failed")
            print(mode, "invalid ZIP rejected" if expected else "READY and stopped", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    check(args.root.resolve(), args.archive.resolve() if args.archive else None)
