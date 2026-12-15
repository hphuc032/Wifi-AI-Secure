"""Read only externally approved Wave 2 assignments. Never generate a real split."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import sqlite3

import numpy as np

from src.training.csv_adapter import DATA_SHA, check

LEGACY_SCOPE = "15bc6b890659f1d145bb807a031a1747be05c7f3195edf0bb687275ce08cc142"
SEQUENCE = "21e34a33220a48780b0870de24de564ca5020b3b02944680103eebdae385ca92"
SOURCE = "AWID3_CSV_DERIVED"
# Update only after independent owner review. A CLI argument cannot grant permission.
OWNER_PINS = frozenset()
CHECKS = {"record_ids", "exact_rows", "exact_sequences", "overlap", "group_integrity",
          "label_conflicts", "cross_configuration", "provenance", "unknown_lineage"}
ROLES = ("TRAIN", "VALIDATION")


def read_pin(api, root, name, pin):
    path = root / name
    check(path.resolve().parent == root and not path.is_symlink(), "unsafe evidence path")
    data = path.read_bytes()
    check(api.sha(data) == pin, "evidence digest " + name)
    return data


def verify_sources(api, manifest, sequence):
    from src.data.awid3_csv_derived.source import POLICY, RAW, SNAPSHOT

    check(manifest["scope"] == "SAMPLE" and manifest["snapshot"] == SNAPSHOT == sequence["snapshot"]
          and manifest["inventory_sha256"] == sequence["inventory_sha256"] == RAW["source"]["manifest_sha256"]
          and manifest["ledger_sha256"] == sequence["ledger_sha256"] == POLICY["ledger_sha256"]
          and manifest["training_authorized"] is False, "snapshot")
    check(sequence["version"] == "sequence-screen/v1" and sequence["scope"] == "PILOT"
          and manifest["mode"] == "RAW" and manifest["status"] == "NOT_OFFICIAL"
          and manifest["dataset"] == "AWID3-CSV-DERIVED-v0.1.0"
          and manifest["spec"] == api.SPECIFICATION and manifest["classes"] == list(api.CLASSES),
          "dataset schema")
    expected = {s["source_id"]: {k: s[k] for k in ("path", "logical_records", "sha256", "size")}
                for s in sequence["selected"]}
    check(len(expected) == len(sequence["selected"]) and expected == manifest["sources"] and
          all(api.digest([SNAPSHOT, s["path"], s["sha256"]]) == sid for sid, s in expected.items()),
          "source identities")
    scope = sorted([s["path"], s["sha256"], s["logical_records"]] for s in expected.values())
    check(api.digest(scope) == LEGACY_SCOPE,
          "legacy sequence scope")
    check(set(manifest["counts"]) == {"raw", "eligible", "quarantined", "missing", "invalid", "range"}
          and all(n == sequence["counts"].get(k, 0) for k, n in manifest["counts"].items())
          and manifest["labels"] == sequence["projection_support"], "projection mismatch")


def validate_split(split, sources, policy):
    check(split["partitions"] == list(ROLES) and split["ordering"] == "SOURCE_ORDINAL"
          and split["ratio"] == [80, 20] and split["capture_independent"] is False
          and split["ties_reviewed"] is True and split["regressions_reviewed"] is True,
          "temporal policy")
    gap = split["embargo"]
    check(type(gap) is int and gap >= 1024 and type(split["context"]) is int
          and 0 <= split["context"] < gap and gap == policy["embargo"], "embargo")
    spans = {}
    for chain in split["chains"]:
        length = 0
        for sid in chain["sources"]:
            check(sid in sources and sid not in spans, "ambiguous sequence")
            spans[sid] = (length, chain["boundary"])
            length += sources[sid]["logical_records"]
        check(length and type(chain["boundary"]) is int and chain["boundary"] == length * 4 // 5
              and gap < min(chain["boundary"], length - chain["boundary"]), "boundary or short chain")
    check(spans.keys() == sources.keys(), "incomplete scope")
    return spans


def role(position, cut, gap):
    if position <= cut - gap:
        return "TRAIN"
    if position > cut + gap:
        return "VALIDATION"
    return "EMBARGO"


def validate_state(api, state, dataset, split, seed, train_sha, count, lo, hi, pairs):
    from src.training.validation import validate_git_sha
    s = api.decode(state)
    validate_git_sha(s["code_sha"])
    check(s["source"] == SOURCE and s["spec"] == api.SPECIFICATION and
          s["fit_scope"] == "TRAIN_ONLY" and s["selector"] == "ALL" and
          s["class_order"] == list(api.CLASSES) and s["release_id"] == dataset
          and s["split_digest"] == split and s["seed"] == seed and s["train_sha256"] == train_sha
          and s["count"] == count and count > 0, "TRAIN state provenance")
    check(s["minimum"] == lo.tolist() and s["maximum"] == hi.tolist()
          and s["constant"] == (lo == hi).tolist() and s["pairs"] == sorted(pairs),
          "TRAIN state statistics")


class EvidenceAudit:
    """One private read-only DATA release and externally pinned evidence set."""

    def __init__(self, api, root, approval, owner_pin, cfg, scratch):
        self.api, self.folder = api, root / "raw"
        self.pin, self.owner_pin = approval["dataset"], owner_pin
        self.split_pin = approval["split"]
        check(self.folder.resolve().parent == root, "release path")
        self.manifest = api.verify_release(self.folder, self.pin)
        sequence = api.decode(read_pin(api, root, "sequence.json", SEQUENCE))
        verify_sources(api, self.manifest, sequence)
        self.expected_counts = {s["source_id"]: s["counts"].get("eligible", 0)
                                for s in sequence["selected"]}
        self.split = split = api.decode(read_pin(api, root, "split.json", self.split_pin))
        check(split["dataset"] == self.pin and split["sequence"] == SEQUENCE, "split binding")
        self.spans = validate_split(split, self.manifest["sources"], approval)
        leakage = api.decode(read_pin(api, root, "leakage.json", approval["leakage"]))
        check(leakage["split"] == self.split_pin and leakage["dataset"] == self.pin
              and leakage["checks"] == dict.fromkeys(CHECKS, "PASS"), "leakage evidence")
        self.mapping = root / "assignment.jsonl"
        check(self.mapping.resolve().parent == root and not self.mapping.is_symlink(), "assignment path")
        self.state = read_pin(api, root, "state.json", approval["state"])
        self.state_pin = approval["state"]
        self.audit(cfg, scratch, approval["min_support"])
        self.provenance = dict(source=SOURCE, evaluation="EXPLORATORY", approval_sha256=owner_pin,
                               snapshot=self.manifest["snapshot"], sequence_sha256=SEQUENCE,
                               leakage_sha256=approval["leakage"], assignment_sha256=split["assignments"],
                               capture_independent=False, partition_support=self.support)

    def _stream(self, size=256):
        running = sha256()
        with self.mapping.open("rb") as fp:
            for x, y, rows in self.api.iter_batches(self.folder, self.pin, size):
                roles = []
                for row in rows:
                    sid, n = row["source"], row["ordinal"]
                    check(type(n) is int and 1 <= n <= self.manifest["sources"][sid]["logical_records"],
                          "source ordinal")
                    offset, boundary = self.spans[sid]
                    expected = role(offset + n, boundary, self.split["embargo"])
                    data = fp.readline(256)
                    running.update(data)
                    check(self.api.decode(data) == [row["id"], expected], "assignment or embargo")
                    roles.append(expected)
                yield x, y, rows, np.asarray(roles)
            check(not fp.read(1) and running.hexdigest() == self.split["assignments"], "assignment pin")

    def audit(self, cfg, scratch, minimum):
        check(type(minimum) is int and minimum >= 1, "minimum support")
        self.support = {k: Counter() for k in ROLES}
        lo, hi = np.full(2, np.inf), np.full(2, -np.inf)
        pairs, fingerprint = set(), sha256()
        last = {}
        source_counts = Counter()
        with closing(sqlite3.connect(scratch / "audit.db")) as db:
            db.execute("CREATE TABLE seen(id TEXT PRIMARY KEY, features TEXT, part TEXT)")
            for x, y, rows, parts in self._stream():
                for row in rows:
                    sid = row["source"]
                    check(row["ordinal"] > last.get(sid, 0)
                          and self.api.digest([sid, row["ordinal"]]) == row["id"],
                          "unstable source order or id")
                    last[sid] = row["ordinal"]
                    source_counts[sid] += 1
                db.executemany("INSERT INTO seen VALUES(?,?,?)",
                               ((r["id"], r["features_sha256"], str(part))
                                for r, part in zip(rows, parts, strict=True)))
                for part in ROLES:
                    self.support[part].update(self.api.CLASSES[i] for i in y[parts == part])
                mask = parts == "TRAIN"
                if mask.any():
                    train = x[mask]
                    lo = np.minimum(lo, train[:, :2].min(axis=0))
                    hi = np.maximum(hi, train[:, :2].max(axis=0))
                    pairs.update((16*train[:, 2] + train[:, 3]).astype(int).tolist())
                    for raw, label in zip(train, y[mask], strict=True):
                        fingerprint.update(raw.tobytes() + label.tobytes())
            check(not db.execute("SELECT 1 FROM seen WHERE part!='EMBARGO' GROUP BY features "
                                 "HAVING count(distinct part)>1 LIMIT 1").fetchone(), "feature overlap")
        check(all(source_counts[s] == v for s, v in self.expected_counts.items()),
              "source eligibility mismatch")
        insufficient = [(k, c, self.support[k][c]) for k in ROLES for c in self.api.CLASSES
                        if self.support[k][c] < minimum]
        check(not insufficient, f"insufficient support {insufficient}")
        check(self.support == self.split["support"], "support mismatch")
        check(fingerprint.hexdigest() == self.split["train_sha256"], "TRAIN fingerprint")
        validate_state(self.api, self.state, self.pin, self.split_pin, cfg["seed"],
                       fingerprint.hexdigest(), self.support["TRAIN"].total(), lo, hi, pairs)


def verify_evidence(api, request, trusted_sha, cfg, scratch):
    check(request and trusted_sha and trusted_sha in OWNER_PINS, "independent DATA owner pin missing")
    root = request.resolve().parent
    approval = api.decode(read_pin(api, root, request.name, trusted_sha))
    check(approval["data_commit"] == DATA_SHA and approval["sequence"] == SEQUENCE
          and approval["scope"] == "EXPLORATORY_ONLY" and approval["config"] == api.digest(cfg)
          and approval["grants"] == ["WAVE2", "SEQUENCE", "TEMPORAL_80_20", "TRAIN_ONLY",
                                     "XGB_BINARY", "XGB_MULTICLASS", "ABLATION"], "owner scope")
    return EvidenceAudit(api, root, approval, trusted_sha, cfg, scratch).provenance

def main():
    """Verification only. No partition output, training or preprocessing fit."""
    import argparse
    import os
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from src.training.csv_adapter import AI, dependency

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--trusted-sha", required=True)
    args = parser.parse_args()
    api = dependency(Path(os.environ["WAVE2_ROOT"]))
    cfg = api.decode((AI / "docs/ai/m2.json").read_bytes())
    with TemporaryDirectory() as tmp:
        try:
            result = verify_evidence(api, args.approval, args.trusted_sha, cfg, Path(tmp))
        except (ValueError, KeyError, OSError, TypeError, sqlite3.Error) as exc:
            parser.error(f"BLOCKED: {exc}")
        print(api.canonical(result).decode())


if __name__ == "__main__":
    main()
