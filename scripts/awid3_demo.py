"""Private AWID3 qualification and exact Validation Reference replay on loopback."""
import argparse
from hashlib import sha256
import os
from pathlib import Path

import httpx

from src.api.awid3_adapter import AWID3Verifier
from src.api.awid3_preflight import EXPECTED, verify_delivery
from src.api.awid3_replay import LocalAWID3Config
from src.api.m2_preflight import inspect_files, require


def replay(root, task, mode, token, port):
    execution = LocalAWID3Config(root, task).load()
    payload = execution.reference_payload(mode)
    declaration = execution.declaration(mode)
    _, _, ref = inspect_files(execution.profile)
    key = sha256(f"awid3/{EXPECTED[task]}/{mode}".encode()).hexdigest()[:32]
    path = "/experimental/replays"
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30,
                      headers={"Authorization": "Bearer " + token}) as client:
        created = client.post(path, content=payload, headers={
            "Content-Type": "text/csv", "Idempotency-Key": key,
            "X-Replay-Manifest": declaration.model_dump_json(),
        })
        created.raise_for_status()
        require(created.json()["csv_sha256"] == sha256(payload).hexdigest()
                and created.json()["total_rows"] == 257, "receipt mismatch")
        events = []
        for start, count in ((0, 256), (256, 1)):
            batch = client.post(f"{path}/{key}/batches",
                                json={"start_row": start, "row_count": count})
            batch.raise_for_status()
            result = batch.json()
            require(len(result["events"]) == count, "incomplete batch")
            events.extend(result["events"])
        require(result["status"] == "COMPLETED" and result["committed_rows"] == 257, "incomplete")
        require([event["predicted_label"] for event in events] == ref["predictions"], "label mismatch")
        for i, event in enumerate(events):
            require(event["event_id"] == f"replay/{key}/{i}"
                    and event["source"] == declaration.input_source
                    and event["alert"] == (event["predicted_label"] != "Normal")
                    and event["confidence"] is None and event["details"]["anomaly_score"] is None,
                    "event mismatch")
        print(task, mode, "256+1", result["status"], "alerts", sum(e["alert"] for e in events))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["verify", "serve", "raw", "prepared"])
    parser.add_argument("task", choices=sorted(EXPECTED))
    parser.add_argument("--port", type=int, default=18771)
    args = parser.parse_args()
    root = Path(os.environ["AWID3_ROOT"])
    if args.action == "verify":
        verify_delivery(Path(os.environ["AWID3_ARCHIVE"]), root)
        print(args.task, "offline maximum absolute deltas", AWID3Verifier(root, args.task).qualify())
        return
    if args.action in ("raw", "prepared"):
        replay(root, args.task, args.action, os.environ["AWID3_DEMO_TOKEN"], args.port)
        return

    import uvicorn
    from src.api.awid3_replay import create_local_app

    app = create_local_app(root, Path(os.environ["AWID3_DEMO_DIR"]), args.task,
                           os.environ["AWID3_DEMO_TOKEN"])
    uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
