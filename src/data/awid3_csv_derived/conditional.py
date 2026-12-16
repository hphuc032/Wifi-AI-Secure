"""Conditional Wave 2 consumer. No automatic authorization of a candidate."""
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .release import iter_batches, verify_release
from .source import (CLASSES, ORDER, SNAPSHOT, canonical, decode, digest, file_sha,
                     require, sha)
from .temporal import PARTS, PIN, candidate, failures
from .expanded import GROUP, POLICY, side
from .source import POLICY as LABEL_POLICY, RAW
from .transform import SPECIFICATION, _validate

# Only independently reviewed decision digests may be installed by DATA.
REVIEWED = frozenset({
    # 293-source temporal pilot, exploratory XGBoost binary and multiclass only.
    "0a47f82aa6d5ab7dcaf66de8308ef6c33158666976ca174bfa3053c68acc39d3",
})
SOURCE = "AWID3_CSV_DERIVED"


def review(report, release, pin, decision):
    require(decision["candidate"] == digest(report) and decision["release"] == pin
            and decision["rule"] == digest(POLICY) == report["policy_digest"]
            and decision["sequence"] == PIN == report["sequence"]
            and decision["scope"] == "EXPLORATORY_XGB_BINARY_MULTICLASS"
            and decision["per_file_floor_confirmed"] is True
            and decision["leakage_cleared"] is True, "decision scope")
    require(release["scope"] == "SAMPLE" and release["snapshot"] == report["snapshot"] == SNAPSHOT
            and release["inventory_sha256"] == report["inventory"]
            and release["ledger_sha256"] == report["ledger"], "release identity")
    require(report["policy"] == POLICY and report["status"] == "REQUIRES_REVIEW"
            and report["inventory"] == RAW["source"]["manifest_sha256"]
            and report["ledger"] == LABEL_POLICY["ledger_sha256"]
            and release["mode"] == "RAW" and release["training_authorized"] is False,
            "unapproved release")
    verify_segments(report["segments"], release["sources"])
    require(not failures(report["support"]) and not report["insufficient"], "insufficient support")
    require(report["exact_cross_screen"] is True and
            all(report["overlap"][key]["shared_keys"] == 0
                for key in ("id", "record", "fields253", "pair253")), "overlap")


def verify_segments(segments, sources):
    # GROUP binds the original 18 plus every file in the three authorized families.
    scope = [[s["path"], s["sha256"], s["frames"]] for s in segments]
    require(len(scope) == len(sources) and scope == sorted(scope) and digest(scope) == GROUP
            and set(sources) == {s["source_id"] for s in segments}, "frozen source scope")
    for s in segments:
        source = sources[s["source_id"]]
        n = s["frames"]
        require(source["logical_records"] == n and source["sha256"] == s["sha256"]
                and source["path"] == s["path"] and s["cut_after"] == n*4//5
                and s["source_id"] == digest([SNAPSHOT, s["path"], s["sha256"]]),
                "segment identity")
        left, right = s["last_train"], s["first_validation"]
        if not s["usable"]:
            require((left, right) == (0, n+1), "excluded source")
            continue
        cut = s["cut_after"]
        require(s["timebase"] == "frame.time_relative" and s["precision"]["qualified"] is True
                and s["last_frame"]-s["first_frame"] == n-1
                and not set(s["clock"])-{"epoch_tie", "relative_tie"}
                and s["reason"] in ("expanded", "standard")
                and 1 <= left <= cut-1024 and cut+1025 <= right <= n
                and s["embargo"] == [cut-left, right-cut-1], "unsafe segment")


def role(n, segment):
    require(1 <= n <= segment["frames"], "ordinal")
    value = side(n, segment)
    return "EMBARGO" if value == "EXCLUDED" else value


def summarize(stream, sources, target=None, segments=None):
    counts = {part: Counter(dict.fromkeys(CLASSES, 0)) for part in PARTS}
    ids = {part: sha256() for part in PARTS}
    assignments, train = sha256(), sha256()
    last = {}
    for x, y, rows in stream:
        for values, label, row in zip(x, y, rows, strict=True):
            sid, n = row["source"], row["ordinal"]
            require(n > last.get(sid, 0) and row["id"] == digest([sid, n]), "duplicate or unordered id")
            last[sid] = n
            part = (role(n, segments[sid]) if segments is not None else
                    candidate(n, sources[sid]["logical_records"]))
            require(part in (*PARTS, "EMBARGO"), "short segment")
            line = canonical([row["id"], part]) + b"\n"
            assignments.update(line)
            if target is not None:
                target.write(line)
            if part in PARTS:
                counts[part][CLASSES[label]] += 1
                ids[part].update(bytes.fromhex(row["id"]))
            if part == "TRAIN":
                train.update(values.tobytes() + label.tobytes())
    require(not failures(counts), "coverage")
    return dict(partitions=list(PARTS), assignments=assignments.hexdigest(), support=counts,
                train_sha256=train.hexdigest(), ids={k: h.hexdigest() for k, h in ids.items()})


def _freeze(train, split, split_pin, dataset, code, seed):
    """Consume a replay of verified TRAIN members only."""
    fp, count, pairs = sha256(), 0, set()
    lo, hi = np.full(2, np.inf), np.full(2, -np.inf)
    for part, x, y in train:
        require(part == "TRAIN", "TRAIN only")
        _validate(x, ORDER)
        require(y.dtype == "<i8" and y.shape == (len(x),) and
                ((y >= 0) & (y < len(CLASSES))).all(), "class order")
        for values, label in zip(x, y, strict=True):
            fp.update(values.tobytes() + label.tobytes())
        count += len(x)
        lo = np.minimum(lo, x[:, :2].min(axis=0))
        hi = np.maximum(hi, x[:, :2].max(axis=0))
        pairs.update((16*x[:, 2]+x[:, 3]).astype(int).tolist())
    require(count and count == sum(split["support"]["TRAIN"].values())
            and fp.hexdigest() == split["train_sha256"], "TRAIN fingerprint")
    return canonical(dict(source=SOURCE, execution_mode="EXPERIMENTAL", spec=SPECIFICATION,
                          release_id=dataset, split_digest=split_pin, fit_scope="TRAIN_ONLY",
                          selector="ALL", class_order=CLASSES, count=count, pairs=sorted(pairs),
                          train_sha256=fp.hexdigest(), minimum=lo.tolist(), maximum=hi.tolist(),
                          constant=(lo == hi).tolist(), code_sha=code, seed=seed, numpy=np.__version__))


def transform_frozen(x, names, state, expected):
    require(sha(state) == expected, "frozen state digest")
    s = decode(state)
    require(s["source"] == SOURCE and s["execution_mode"] == "EXPERIMENTAL"
            and s["class_order"] == list(CLASSES) and s["spec"] == SPECIFICATION
            and s["fit_scope"] == "TRAIN_ONLY" and s["selector"] == "ALL", "frozen state")
    _validate(x, names)
    lo, hi = np.asarray(s["minimum"]), np.asarray(s["maximum"])
    require(lo.shape == hi.shape == (2,) and (lo <= hi).all()
            and (lo >= [1, 0]).all() and (hi <= [4294967295, 65535]).all()
            and s["constant"] == (lo == hi).tolist(), "frozen bounds")
    z = np.zeros((len(x), 71), dtype="<f8")
    np.divide(x[:, :2]-lo, hi-lo, out=z[:, :2], where=hi != lo)
    z[np.arange(len(x)), 2+(16*x[:, 2]+x[:, 3]).astype(int)] = 1
    z[:, 66:] = x[:, 4:]
    require(np.isfinite(z).all(), "nonfinite prepared")
    return z, dict(feature_order_sha256=digest(SPECIFICATION["prepared"]),
                   schema=digest(SPECIFICATION), state_sha256=expected)


def materialize(raw, candidate_file, decision_file, trusted, destination, code, seed):
    """Atomic private split and state, bound to independently reviewed evidence."""
    require(trusted in REVIEWED and file_sha(decision_file) == trusted, "DATA decision not installed")
    decision = decode(decision_file.read_bytes())
    require(digest(decision) == trusted, "canonical decision")
    dataset = decision["release"]
    report = decode(candidate_file.read_bytes())
    manifest = verify_release(raw, dataset)
    review(report, manifest, dataset, decision)
    sources = manifest["sources"]
    segments = {s["source_id"]: s for s in report["segments"]}

    def stream():
        return iter_batches(raw, dataset)

    def training():
        for x, y, rows in stream():
            mask = [role(r["ordinal"], segments[r["source"]]) == "TRAIN"
                    for r in rows]
            if any(mask):
                yield "TRAIN", x[mask], y[mask]

    split = summarize(stream(), sources, segments=segments)
    require(split["support"] == report["support"], "support drift")
    split.update(dataset=dataset, sequence=PIN, decision=trusted, policy=POLICY,
                 segments=report["segments"], capture_independent=False)
    split_pin = digest(split)
    require(not destination.resolve().is_relative_to(raw.resolve()), "unsafe output")
    if not destination.exists():
        expected_state = _freeze(training(), split, split_pin, dataset, code, seed)
        with TemporaryDirectory(dir=destination.parent) as scratch:
            folder = Path(scratch) / "release"
            folder.mkdir()
            with (folder / "assignment.jsonl").open("xb") as fp:
                replay = summarize(stream(), sources, fp, segments)
            require(all(split[k] == v for k, v in replay.items()), "assignment drift")
            (folder / "split.json").write_bytes(canonical(split))
            state = expected_state
            (folder / "state.json").write_bytes(state)
            (folder / "SHA256SUMS").write_text(
                "".join(f"{file_sha(folder / name)}  {name}\n" for name in
                        ("assignment.jsonl", "split.json", "state.json")), encoding="ascii", newline="")
            os.rename(folder, destination)
    require(file_sha(destination / "split.json") == split_pin and
            file_sha(destination / "assignment.jsonl") == split["assignments"], "partition drift")
    state = (destination / "state.json").read_bytes()
    checks = "".join(f"{file_sha(destination / name)}  {name}\n" for name in
                     ("assignment.jsonl", "split.json", "state.json"))
    require((destination / "SHA256SUMS").read_bytes() == checks.encode(), "checkpoint digest")
    s = decode(state)
    require(s["source"] == SOURCE and s["split_digest"] == split_pin and s["release_id"] == dataset
            and s["train_sha256"] == split["train_sha256"] and s["code_sha"] == code
            and s["seed"] == seed and s["fit_scope"] == "TRAIN_ONLY", "state drift")
    return split, state
