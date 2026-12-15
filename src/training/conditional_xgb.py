"""Opt-in DATA-to-AI connection for the conditional 18-file pilot only."""
import heapq

import numpy as np

from src.training.csv_adapter import Dataset, check

DATA_PILOT = "38e721306e6c2a93976b64cfa2f17afabbf5d5ee"
SOURCE = "AWID3_CSV_DERIVED"


def reviewed(pin):
    from src.data.awid3_csv_derived.conditional import REVIEWED
    return pin in REVIEWED


class Approved(Dataset):
    def __init__(self, api, raw, workspace, decision, trusted, cfg):
        from src.data.awid3_csv_derived.conditional import materialize
        from src.data.awid3_csv_derived.temporal import PIN

        check(reviewed(trusted), "no independently reviewed passing decision")
        check(decision and decision.is_file() and api.file_sha(decision) == trusted, "decision digest")
        scope = api.decode(decision.read_bytes())
        check(scope["config"] == api.digest(cfg) and cfg["seed"] == 42
              and 1 <= cfg["max_per_class"] <= 5000, "configuration approval")
        check(not workspace.resolve().is_relative_to(decision.resolve().parent), "separate output required")
        workspace.mkdir(parents=True, exist_ok=True)
        snapshot = workspace / "frozen"
        split, state = materialize(raw, decision.parent / "candidate.json", decision, trusted,
                                   snapshot, DATA_PILOT, cfg["seed"])
        self.api, self.folder, self.pin = api, raw, split["dataset"]
        self.mapping = snapshot / "assignment.jsonl"
        self.split = dict(assignment_sha256=split["assignments"])
        self.split_pin = api.digest(split)
        self.state, self.state_pin = state, api.sha(state)
        self.owner_pin = trusted
        self.provenance = dict(source=SOURCE, evaluation="EXPLORATORY", approval_sha256=trusted,
                               snapshot=api.verify_release(raw, self.pin)["snapshot"],
                               sequence_sha256=PIN, candidate_sha256=scope["candidate"],
                               assignment_sha256=split["assignments"], data_commit=DATA_PILOT,
                               capture_independent=False, partition_support=split["support"])

    def stream(self, size=256):
        from src.data.awid3_csv_derived.temporal import candidate

        sources = self.api.verify_release(self.folder, self.pin)["sources"]
        check(self.api.file_sha(self.mapping) == self.split["assignment_sha256"], "partition pin")
        with self.mapping.open("rb") as handle:
            for x, y, rows in self.api.iter_batches(self.folder, self.pin, size):
                roles = []
                for row in rows:
                    role = candidate(row["ordinal"], sources[row["source"]]["logical_records"])
                    check(self.api.decode(handle.readline(256)) == [row["id"], role], "partition drift")
                    roles.append(role)
                yield x, y, rows, np.asarray(roles)
            check(not handle.read(1), "extra assignments")

    def sample(self, seed, limit, *, normal_only=False):
        check(not normal_only and type(limit) is int and 1 <= limit <= 5000, "sample")
        pools = {i: [] for i in range(len(self.api.CLASSES))}
        position = 0
        for x, y, rows, roles in self.stream():
            for i in np.flatnonzero(roles == "TRAIN"):
                label = int(y[i])
                rid = rows[i]["id"]
                rank = int(self.api.digest([seed, rid]), 16)
                heap = pools[label]
                heapq.heappush(heap, (-rank, position, rid, x[i].copy(), label))
                if len(heap) > limit:
                    heapq.heappop(heap)
                position += 1
        check(all(pools.values()), "missing TRAIN class")
        retained = sorted((r for heap in pools.values() for r in heap), key=lambda r: r[1])
        _, _, ids, xs, ys = zip(*retained, strict=True)
        return np.stack(xs), np.asarray(ys, dtype="<i8"), self.api.digest(ids)
