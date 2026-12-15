"""Opt-in boundary to the pinned, read-only Wave 2 checkout."""
import csv
import heapq
import importlib
import sqlite3
import subprocess
from contextlib import closing
from hashlib import sha1
from pathlib import Path

import numpy as np

DATA_SHA = "efa1671fdcce3775100fed3fb7992b0ea1e7485a"
# Preserve verification of the previously published pilot checkout.
AUDIT_57 = "38e721306e6c2a93976b64cfa2f17afabbf5d5ee"
PREVIOUS_PILOT = "b4a9d8a8c1cdc95f760a7f068e5a853afb643791"
AI = Path(__file__).resolve().parents[2]
BINARY = ("Normal", "Attack")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def dependency(root):
    """Bind one trusted local checkout per process, never an input-supplied Python path."""
    import src.data
    root = root.resolve(strict=True)
    from src.training.conditional_xgb import DATA_PILOT
    revision = git(root, "rev-parse", "HEAD")
    check(revision in (DATA_SHA, DATA_PILOT, PREVIOUS_PILOT, AUDIT_57), "Wave 2 revision")
    package = "src/data/awid3_csv_derived"
    listing = git(root, "ls-tree", "-r", revision, package, "src/data/g2_internal.py",
                  "docs/data/G2_INTERNAL_V1.json", "docs/data/awid3_csv_derived_v0_1_0")
    for entry in listing.splitlines():
        meta, path = entry.split("\t")
        file = root / path
        check(not file.is_symlink() and file.resolve().is_relative_to(root), "dependency path")
        data = file.read_bytes().replace(b"\r\n", b"\n")
        blob = sha1(b"blob %d\0" % len(data) + data).hexdigest()
        check(blob == meta.split()[-1], "Wave 2 dependency changed")
    check(not git(root, "status", "--porcelain", "--", package, "src/data/g2_internal.py"),
          "dirty dependency")
    folder = str(root / "src/data")
    if folder not in src.data.__path__:
        src.data.__path__.append(folder)
    for name in ("g2_internal", "awid3_csv_derived", "awid3_csv_derived.release"):
        module = importlib.import_module("src.data." + name)
        check(Path(module.__file__).resolve().is_relative_to(root), "DATA module shadowed")
    return module


def fixture(folder, api):
    """Generate all classes from scratch, with explicit independent fixture assignments."""
    from src.data.awid3_csv_derived.source import HEADER, INDEX
    source = folder / "input"
    (source / "CSV").mkdir(parents=True)
    inventory = []
    assignments = {}
    for part, count in (("TRAIN", 32), ("VALIDATION", 20)):
        name = f"CSV/{part}.csv"
        path = source / name
        with path.open("w", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(HEADER)
            for i in range(count):
                for label, cls in enumerate(api.CLASSES):
                    row = [""] * 253 + [cls]
                    row[0] = f"synthetic-{part}-{i}-{label}"
                    raw = [100 + label*23 + i % 13, (i*5 + label) % 61, label % 4, label,
                           label % 2, (label >> 1) % 2, (label >> 2) % 2, i % 2, i % 3 == 0]
                    for col, value in zip(INDEX, raw, strict=True):
                        row[col] = str(int(value))
                    writer.writerow(row)
        inventory.append(dict(path=name, size=path.stat().st_size, sha256=api.file_sha(path),
                              logical_records=count * len(api.CLASSES)))
        assignments[name] = part
    ledger = folder / "ledger"
    ledger.write_bytes(b"")
    index = folder / "inventory"
    index.write_bytes(api.canonical(dict(scope="SYNTHETIC", files=inventory,
                                         ledger_sha256=api.file_sha(ledger))))
    dataset = folder / "raw"
    pin = api.build_dataset(source, index, ledger, dataset, synthetic=True, shard_rows=300)
    manifest = api.verify_release(dataset, pin)
    mapping = folder / "assignment.jsonl"
    with mapping.open("wb") as stream:
        for _, _, origins in api.iter_batches(dataset, pin):
            for row in origins:
                path = manifest["sources"][row["source"]]["path"]
                stream.write(api.canonical([row["id"], assignments[path]]) + b"\n")
    split = dict(version="m2-synthetic/v1", scope="SYNTHETIC", dataset=pin,
                 assignment_sha256=api.file_sha(mapping), permission="FIXTURE_ONLY")
    (folder / "split.json").write_bytes(api.canonical(split))
    return dataset, pin, mapping, api.digest(split)


class Dataset:
    """Digest-bound raw view. Each stream is consumed completely before publication."""
    def __init__(self, api, dataset, pin, mapping, split_pin, scratch):
        self.api, self.folder, self.pin = api, dataset, pin
        self.mapping, self.split_pin = mapping, split_pin
        self.manifest = m = api.verify_release(dataset, pin)
        check(m["scope"] == "SYNTHETIC" and m["mode"] == "RAW" and
              m["dataset"] == "AWID3-CSV-DERIVED-v0.1.0" and m["training_authorized"] is False
              and m["groups"]["conflicting_labels"] == 0 and m["groups"]["duplicate_features"] == 0,
              "ineligible dataset")
        check(m["counts"]["eligible"] == sum(m["labels"].values()) and
              len(m["classes"]) == 14 and api.CLASSES[0] == "Normal", "eligibility")
        self.split = api.decode(mapping.with_name("split.json").read_bytes())
        expected = dict(version="m2-synthetic/v1", scope="SYNTHETIC", dataset=pin,
                        assignment_sha256=api.file_sha(mapping), permission="FIXTURE_ONLY")
        check(self.split == expected and api.digest(expected) == split_pin, "split approval or identity")
        with closing(sqlite3.connect(scratch / "seen.db")) as conn:
            conn.execute("CREATE TABLE seen(id TEXT PRIMARY KEY, features TEXT UNIQUE)")
            for _, _, rows, _ in self.stream():
                conn.executemany("INSERT INTO seen VALUES (?,?)",
                                 ((r["id"], r["features_sha256"]) for r in rows))

    def stream(self, size=256):
        api = self.api
        check(api.file_sha(self.mapping) == self.split["assignment_sha256"], "split changed")
        with self.mapping.open("rb") as stream:
            for x, y, rows in api.iter_batches(self.folder, self.pin, size):
                roles = []
                for row in rows:
                    pair = api.decode(stream.readline(256))
                    check(isinstance(pair, list) and len(pair) == 2 and pair[0] == row["id"]
                          and pair[1] in ("TRAIN", "VALIDATION"), "assignment or record mismatch")
                    roles.append(pair[1])
                yield x, y, rows, np.array(roles)
            check(not stream.read(1), "extra assignment")

    def sample(self, seed, limit, *, normal_only=False):
        """Bottom-k hashes per original class, without replacement, TRAIN only."""
        check(type(limit) is int and 1 <= limit <= 5000, "sample cap")
        pools = {}
        for x, y, rows, roles in self.stream():
            for i in np.flatnonzero(roles == "TRAIN"):
                label = int(y[i])
                if normal_only and label:
                    continue
                key = label
                rid = rows[i]["id"]
                item = (-int(self.api.digest([seed, rid]), 16), rid, x[i].copy(), label)
                heap = pools.setdefault(key, [])
                heapq.heappush(heap, item)
                if len(heap) > limit:
                    heapq.heappop(heap)
        samples = sorted(item for pool in pools.values() for item in pool)
        check(samples, "empty TRAIN")
        _, ids, xs, ys = zip(*samples, strict=True)
        return np.stack(xs), np.asarray(ys, dtype="<i8"), self.api.digest(ids)


def preflight_real(api, request, trusted_sha):
    """AI review envelope, never a source of authority for DATA or permission to train."""
    check(request and trusted_sha, "missing externally pinned owner evidence")
    data = request.read_bytes()
    check(api.sha(data) == trusted_sha, "review envelope identity")
    evidence = api.decode(data)
    check(evidence["data_commit"] == DATA_SHA and evidence["scope"] == "EXPLORATORY_ONLY"
          and evidence["partitions"] == ["TRAIN", "VALIDATION"], "unapproved scope")
    root = request.parent.resolve()
    for key in ("wave2_acceptance", "sequence", "exception_approval", "split", "leakage",
                "preprocessing_approval"):
        path = root / (key + ".json")
        check(path.resolve().parent == root and api.file_sha(path) == evidence["sha256"][key],
              "evidence digest")
    manifest = api.verify_release(root / "raw", evidence["dataset"])
    check(manifest["scope"] == "INTERNAL", "sample or fixture is not an approved dataset")
    raise ValueError("DATA split verifier and split-bound real TRAIN state API unavailable")
