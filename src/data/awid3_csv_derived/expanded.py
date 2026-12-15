"""293-file pilot audit, no materialization. Run with -m from the DATA checkout."""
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

GROUP = "bd57b6db1e5bf9e1bf984eb1c1f2f4ab73fa810e1b99598b8b18b45deb8eb862"
FAMILIES = ("4.Rogue_AP", "11.SSDP", "12.Evil_Twin")
POLICY = dict(RULE, authority="original18 + all files in pinned families",
              families=list(FAMILIES), ties="whole retained crossing relative runs",
              scope=GROUP, discontinuity="exclude source; no concatenation",
              timebase="relative; monotone clocks, exact delta, offset range <=1s, subsecond step")
KEYS = ("id", "record", "fields253", "pair253", "raw9")
DT = np.dtype([(k, "V32") for k in KEYS] + [("side", "i1"), ("label", "i1")])


def tied(a, b):
    return a[2] == b[2]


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
    allowed = set(old) | {s.path for s in sources if s.path.split("/")[1] in FAMILIES}
    scope = [s for s in sources if s.path in allowed]
    require(len(scope) == len({s.sha256 for s in scope}) == 293 and pin == prior["inventory_sha256"]
            and set(old) <= {s.path for s in scope}
            and digest(sorted([s.path, s.sha256, s.logical_records] for s in scope)) == GROUP,
            "scope mismatch")
    return scope, old, pin


def precision(times):
    """Epoch is often rounded to seconds. Compare offset span within one file only."""
    valid = [x for x in times[1:] if x]
    offsets = [x[1]-x[2] for x in valid]
    span = max(offsets)-min(offsets) if valid else None
    step = min((x[3] for x in valid[1:] if x[3] > 0), default=None)
    return dict(offset_span_s=str(span), min_positive_delta_s=str(step),
                relative_places=max((-x[2].as_tuple().exponent for x in valid), default=0),
                epoch_places=max((-x[1].as_tuple().exponent for x in valid), default=0),
                qualified=span is not None and span <= 1 and step is not None and step < 1)


def inspect(args):
    root, src, known, entries, directory = args
    ledger = Ledger.__new__(Ledger)
    ledger.pending = entries
    n = src.logical_records
    require(0 < n <= 50111, "unbounded source")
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
    evidence = precision(times)
    if not evidence["qualified"]:
        invalid.add("precision")
    left, right, reason = (0, n+1, "discontinuity") if invalid else retained(times)
    cut = n*4//5
    nominal = not invalid and tied(times[cut], times[cut+1])
    if left and (not (index["label"][:left] >= 0).any() or
                 not (index["label"][right-1:] >= 0).any()):
        left, right, reason = 0, n+1, "empty_projected_side"
    segment = dict(path=src.path, source_id=sid, sha256=src.sha256, frames=n, cut_after=cut,
                   last_train=left, first_validation=right, ordered_digest=chain.hexdigest(),
                   clock=faults, precision=evidence, timebase="frame.time_relative",
                   family=src.path.split("/")[1], logical_records=n, first_frame=times[1][0] if times[1] else None,
                   last_frame=times[-1][0] if times[-1] else None, nominal_tie=nominal, reason=reason, usable=bool(left),
                   origin="original18" if known else "family expansion")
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
        if key == "raw9":
            start = np.r_[0, np.flatnonzero(~same)+1]
            out[key]["ambiguous_keys"] = int((np.minimum.reduceat(data["label"], start) !=
                                               np.maximum.reduceat(data["label"], start)).sum())
        del data
    return out


def checkpoint(args):
    root, src, known, entries, directory = args
    sid = digest([SNAPSHOT, src.path, src.sha256])
    path = directory / (sid + ".json")
    if path.exists():
        item = decode(path.read_bytes())
        require(item["version"] == file_sha(Path(__file__)) and item["result"]["source_id"] == sid
                and item["index"] == file_sha(directory / sid)
                and file_sha(root / src.path) == src.sha256, "checkpoint mismatch")
        return item["result"]
    result = inspect(args)
    payload = dict(version=file_sha(Path(__file__)), index=file_sha(directory / sid), result=result)
    path.write_bytes(canonical(payload))
    return result


def run(root, manifest, ledger, sequence, output, jobs, cache=None):
    require(1 <= jobs <= 8, "worker cap")
    files, old, pin = selected(root, manifest, sequence)
    exclusions = Ledger(ledger, files)
    by_path = {s.path:{} for s in files}
    for key, entry in exclusions.pending.items():
        by_path[key[0]][key] = entry
    from contextlib import nullcontext
    if cache:
        require(not cache.resolve().is_relative_to(root.resolve()), "unsafe cache")
        cache.mkdir(exist_ok=True)
    with (nullcontext(cache) if cache else TemporaryDirectory(dir=output.parent)) as temp:
        args = [(root, s, old.get(s.path), by_path[s.path], Path(temp)) for s in files]
        segments = []
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            for item in pool.map(checkpoint, args):
                item["counts"] = Counter(item["counts"])
                segments.append(item)
                if len(segments) % 20 == 0:
                    print(len(segments), flush=True)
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
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    run(**vars(parser.parse_args()))
