"""57-file pilot audit, no materialization. Run with -m from the DATA checkout."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .ledger import Ledger
from .reader import iter_records
from .sequence_evidence import clock, issues
from .source import (CLASSES, INDEX, SNAPSHOT, canonical, decode, digest, file_sha,
                     require, verify_snapshot)
from .temporal import PIN, PARTS, RULE, failures
from .transform import InvalidFeature, parse

GROUP = "b5b4325d0e74b83499f8e0f3e30d6ba61f7662893f297065120951c9b37080a9"
POLICY = dict(RULE, authority="conditional pilot + all 40 RogueAP files",
              ties="exclude whole crossing epoch OR relative runs after original-frame gap",
              scope=GROUP, discontinuity="exclude source; no concatenation")
KEYS = ("id", "record", "fields253", "pair253", "raw9")
DT = np.dtype([(k, "V32") for k in KEYS] + [("side", "i1"), ("label", "i1")])


def tied(a, b):
    return a[1] == b[1] or a[2] == b[2]


def retained(times):
    """One-based inclusive last TRAIN and first Validation. Zero is a sentinel."""
    n = len(times)-1
    cut = n*4//5
    left, right = cut-1024, cut+1025
    if left < 1 or right > n:
        return 0, n+1, "short"
    if not tied(times[left], times[right]):
        return left, right, "standard"
    while left and tied(times[left], times[left+1]):
        left -= 1
    while right <= n and tied(times[right-1], times[right]):
        right += 1
    if not left or right > n:
        return 0, n+1, "empty_after_tie"
    require(not tied(times[left], times[right]), "residual tie")
    return left, right, "expanded"


def side(n, segment):
    if n <= segment["last_train"]:
        return "TRAIN"
    if n >= segment["first_validation"]:
        return "VALIDATION"
    return "EXCLUDED"


def selected(root, manifest, sequence):
    require(file_sha(sequence) == PIN, "sequence pin")
    prior = decode(sequence.read_bytes())
    old = {x["path"]: x for x in prior["selected"]}
    sources, pin, _ = verify_snapshot(root, manifest)
    rogue = sorted((s for s in sources if s.path.startswith("CSV/4.Rogue_AP/")),
                   key=lambda s: int(Path(s.path).stem.split("_")[-1]))
    require(digest([[s.path, s.sha256, s.logical_records] for s in rogue]) == GROUP, "family pin")
    allowed = old.keys() | {s.path for s in rogue}
    scope = [s for s in sources if s.path in allowed]
    require(len(scope) == len({s.sha256 for s in scope}) == 57 and pin == prior["inventory_sha256"],
            "scope mismatch")
    return scope, old, pin


def inspect(args):
    root, src, known, entries, directory = args
    ledger = Ledger.__new__(Ledger)
    ledger.pending = entries
    n = src.logical_records
    require(0 < n <= 50000, "unbounded source")
    sid = digest([SNAPSHOT, src.path, src.sha256])
    times, faults, counts = [None], Counter(), Counter()
    index = np.zeros(n, dtype=DT)
    index["label"] = -1
    chain = sha256()
    previous = None
    for row in iter_records(root, src):
        pos = row.ordinal
        rec = index[pos-1]
        key = bytes.fromhex(digest([sid, pos]))
        checksum = bytes.fromhex(row.checksum)
        chain.update(key+checksum)
        now = clock(row.fields)
        if now is None:
            faults["missing_clock"] += 1
        if pos > 1:
            faults.update(issues(times[-1], now))
        times.append(now)
        label = ledger.classify(src, row)
        if label is None:
            counts["quarantined"] += 1
            previous = None
            continue
        try:
            raw = parse([row.fields[i] for i in INDEX])
        except InvalidFeature as exc:
            counts[str(exc)] += 1
            previous = None
            continue
        fields = bytes.fromhex(digest(row.fields[:-1]))
        rec["id"], rec["record"], rec["fields253"] = key, checksum, fields
        rec["raw9"], rec["label"] = bytes.fromhex(digest(raw)), label
        if previous is not None:
            rec["pair253"] = sha256(previous+fields).digest()
        previous = fields
    ledger.finish()
    if known:
        require(known["ordered_digest"] == chain.hexdigest(), "lineage drift")
    invalid = set(faults) - {"relative_tie", "epoch_tie"}
    left, right, reason = (0, n+1, "discontinuity") if invalid else retained(times)
    cut = n*4//5
    nominal = not invalid and tied(times[cut], times[cut+1])
    if left and (not (index["label"][:left] >= 0).any() or
                 not (index["label"][right-1:] >= 0).any()):
        left, right, reason = 0, n+1, "empty_projected_side"
    segment = dict(path=src.path, source_id=sid, sha256=src.sha256, frames=n, cut_after=cut,
                   last_train=left, first_validation=right, ordered_digest=chain.hexdigest(),
                   clock=faults, nominal_tie=nominal, reason=reason, usable=bool(left),
                   origin="original18" if known else "RogueAP expansion")
    support = {p: Counter() for p in PARTS}
    identities = {p: sha256() for p in PARTS}
    if left:
        require(cut-left >= 1024 and right-cut-1 >= 1024 and
                not tied(times[left], times[right]), "unsafe boundary")
        segment["embargo"] = [cut-left, right-cut-1]
    for i in np.flatnonzero(index["label"] >= 0):
        part = side(i+1, segment)
        if part == "EXCLUDED":
            counts["embargo" if left else "excluded_source"] += 1
            continue
        counts[part] += 1
        rec = index[i]
        rec["side"] = 1 if part == "TRAIN" else 2
        if not i or index[i-1]["side"] != rec["side"]:
            rec["pair253"] = bytes(32)
        support[part][CLASSES[rec["label"]]] += 1
        identities[part].update(rec["id"].tobytes())
    require(counts.total() == n, "accounting")
    index[index["side"] > 0].tofile(directory / sid)
    return dict(segment, counts=counts, support=support,
                id_digests={p: v.hexdigest() for p,v in identities.items()})


def overlap(directory, segments):
    """Sort hashes only, never reorder source observations or partition membership."""
    out = {}
    for key in KEYS:
        arrays = []
        for s in segments:
            block = np.fromfile(directory / s["source_id"], dtype=DT)
            if key == "pair253":
                block = block[block[key] != np.void(bytes(32))]
            rows = np.empty(len(block), dtype=[("hash","V32"),("side","i1"),("label","i1")])
            rows["hash"], rows["side"], rows["label"] = block[key], block["side"], block["label"]
            arrays.append(rows)
        data = np.concatenate(arrays)
        del arrays
        data.sort(order=["hash","side","label"])
        same = data["hash"][1:] == data["hash"][:-1]
        cross = same & (data["side"][1:] != data["side"][:-1])
        out[key] = dict(repeats=int(same.sum()), shared_keys=int(cross.sum()),
                        conflicting=bool((same & (data["label"][1:] != data["label"][:-1])).any()))
        del data
    return out


def run(root, manifest, ledger, sequence, output, jobs):
    require(1 <= jobs <= 6, "worker cap")
    files, old, pin = selected(root, manifest, sequence)
    exclusions = Ledger(ledger, files)
    by_path = {s.path:{} for s in files}
    for key, entry in exclusions.pending.items():
        by_path[key[0]][key] = entry
    with TemporaryDirectory(dir=output.parent) as temp:
        args = [(root, s, old.get(s.path), by_path[s.path], Path(temp)) for s in files]
        segments = []
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            for item in pool.map(inspect, args):
                segments.append(item)
                print(len(segments), item["path"], item["reason"], flush=True)
        audit = overlap(Path(temp), segments)
    support = {p: Counter(dict.fromkeys(CLASSES, 0)) for p in PARTS}
    for s in segments:
        for p in PARTS:
            support[p].update(s["support"][p])
    counts = sum((s["counts"] for s in segments), Counter())
    checks = not any(audit[k]["shared_keys"] for k in KEYS[:-1])
    report = dict(policy=POLICY, policy_digest=digest(POLICY), sequence=PIN, snapshot=SNAPSHOT,
                  inventory=pin, ledger=exclusions.pin, segments=segments, counts=counts,
                  support=support, insufficient=failures(support), overlap=audit,
                  exact_cross_screen=checks, verified_capture_groups=0,
                  status="BLOCKED" if failures(support) or not checks else "REQUIRES_REVIEW")
    with output.open("xb") as fp:
        fp.write(canonical(report))
    print(counts, failures(support), digest(report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "manifest", "ledger", "sequence", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    run(**vars(parser.parse_args()))
