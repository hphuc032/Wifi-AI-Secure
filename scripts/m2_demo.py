"""Run from the repository with python -m scripts.m2_demo. Loopback only."""
import argparse
from hashlib import sha256
import os
from pathlib import Path

import httpx

from src.api.m2_replay import LocalM2Config, canonical_csv
from src.api.m2_preflight import inspect_files, require


def replay(config, token, port, mode):
    # Client verifies its own local inputs. Server re-verifies independently.
    execution = config.load()
    _, _, ref = inspect_files(execution.profile)
    payload = canonical_csv(mode, ref[mode])
    key = sha256(f"{execution.profile.observed_manifest_sha256}/{mode}".encode()).hexdigest()[:32]
    path = "/experimental/replays"
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False,
                      headers={"Authorization": "Bearer " + token}) as client:
        created = client.post(path, content=payload, headers={
            "Content-Type": "text/csv", "Idempotency-Key": key,
            "X-Replay-Manifest": execution.declaration(mode).model_dump_json(),
        })
        created.raise_for_status()
        require(created.json()["csv_sha256"] == sha256(payload).hexdigest(), "upload")
        events = []
        for start, count in ((0, 256), (256, 1)):
            batch = client.post(f"{path}/{key}/batches", json={"start_row": start, "row_count": count})
            batch.raise_for_status()
            events.extend(batch.json()["events"])
        require(batch.json()["status"] == "COMPLETED", "incomplete")
        require([e["predicted_label"] for e in events] == ref["predictions"], "label parity")
        for i, event in enumerate(events):
            require(event["event_id"] == f"replay/{key}/{i}" and
                    event["alert"] == (event["predicted_label"] != "Normal") and
                    event["confidence"] is None and event["details"]["anomaly_score"] is None,
                    "event mismatch")
        print(config.task, mode, key, "events", len(events), "alerts", sum(e["alert"] for e in events))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("serve", "raw", "prepared", "verify"))
    parser.add_argument("task", choices=("binary", "multiclass"))
    parser.add_argument("--port", type=int, default=18761)
    args = parser.parse_args()
    config = LocalM2Config(Path(os.environ["M2_ROOT"]), args.task)
    if args.action == "verify":
        print(config.qualify())
        return
    token = os.environ["M2_DEMO_TOKEN"]
    if args.action == "serve":
        import uvicorn
        from src.api.main import create_app

        database = Path(os.environ["M2_DEMO_DB"]).resolve()
        require(database.is_absolute() and not database.is_relative_to(Path(__file__).resolve().parents[1]),
                "use an isolated database outside Git")
        app = create_app(database, experimental_replay_runtime=config,
                         experimental_inference_token=token)
        uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False)
    else:
        replay(config, token, args.port, args.action)


if __name__ == "__main__":
    main()
