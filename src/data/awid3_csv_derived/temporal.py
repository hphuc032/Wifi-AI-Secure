"""Ordinal-only diagnostics. A candidate is never an authorization or a release."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .ledger import Ledger
from .reader import iter_records
from .sequence_evidence import clock, issues
from .source import (CLASSES, INDEX, SNAPSHOT, canonical, decode, digest, require,
                     sha, verify_snapshot)
from .transform import InvalidFeature, parse

PIN = "21e34a33220a48780b0870de24de564ca5020b3b02944680103eebdae385ca92"
RULE = dict(ratio=[80, 20], gap=1024, minimum_train=100, minimum_validation=30,
            ordering="original logical ordinal", candidate="per isolated file, floor",
            ties="reject if epoch or relative ties across cut or embargo edges",
            authority="owner conditional temporal pilot / 18-source scope")
PARTS = ("TRAIN", "VALIDATION")


def candidate(n, length):
    require(1 <= n <= length, "ordinal")
    cut = length * 4 // 5
    if min(cut, length-cut) <= RULE["gap"]:
        return "SHORT"
    if n <= cut - RULE["gap"]:
        return "TRAIN"
    if n > cut + RULE["gap"]:
        return "VALIDATION"
    return "EMBARGO"


def failures(counts):
    return {label: [counts["TRAIN"][label], counts["VALIDATION"][label]] for label in CLASSES
            if counts["TRAIN"][label] < RULE["minimum_train"]
            or counts["VALIDATION"][label] < RULE["minimum_validation"]}


def inspect_source(source, rows, ledger, expected):
    length = source.logical_records
    cut = length * 4 // 5
    edges = {cut-1024, cut, cut+1024}
    problems = Counter()
    hits = {}
    counts = {name: Counter() for name in PARTS}
    totals = Counter()
    sid = digest([SNAPSHOT, source.path, source.sha256])
    require(sid == expected["source_id"], "source identity")
    order = sha256()
    ids = {name: sha256() for name in PARTS}
    last = None
    for n, row in enumerate(rows, 1):
        require(n == row.ordinal, "ordinal gap")
        key = bytes.fromhex(digest([sid, n]))
        order.update(key + bytes.fromhex(row.checksum))
        current = clock(row.fields)
        if current is None:
            problems["invalid_clock"] += 1
        if n > 1:
            flags = issues(last, current)
            problems.update(f for f in flags if not f.endswith("_tie"))
            if n-1 in edges and flags:
                hits[str(n-1)] = flags
        last = current
        label = ledger.classify(source, row)
        if label is None:
            totals["quarantined"] += 1
            continue
        try:
            parse([row.fields[i] for i in INDEX])
        except InvalidFeature as exc:
            totals[str(exc)] += 1
            continue
        part = candidate(n, length)
        totals[part] += 1
        if part in PARTS:
            counts[part][CLASSES[label]] += 1
            ids[part].update(key)
    require(totals.total() == length and order.hexdigest() == expected["ordered_digest"],
            "ordered byte identity")
    if min(cut, length-cut) <= 1024:
        problems["short_source"] += 1
    return dict(source=source.path, source_id=sid, sha256=source.sha256, frames=length,
                ordered_digest=order.hexdigest(), cut_after=cut, edge_issues=hits,
                issues=problems, counts=totals, support=counts, usable=not (hits or problems),
                candidate_id_digests={k: v.hexdigest() for k, v in ids.items()})


def scan(root, inventory, ledger, sequence, output):
    payload = sequence.read_bytes()
    require(sha(payload) == PIN, "sequence pin")
    seq = decode(payload)
    selected = {r["path"]: r for r in seq["selected"]}
    require(len(selected) == 18 and seq["snapshot"] == SNAPSHOT, "scope")
    files, pin, _ = verify_snapshot(root, inventory, sample=list(selected))
    exclusions = Ledger(ledger, files)
    require(pin == seq["inventory_sha256"] and exclusions.pin == seq["ledger_sha256"], "input")
    segments = []
    support = {p: Counter(dict.fromkeys(CLASSES, 0)) for p in PARTS}
    safe = {p: c.copy() for p, c in support.items()}
    for source in files:
        item = inspect_source(source, iter_records(root, source), exclusions, selected[source.path])
        segments.append(item)
        for part in PARTS:
            support[part].update(item["support"][part])
            if item["usable"]:
                safe[part].update(item["support"][part])
        print(len(segments), source.path, item["edge_issues"], flush=True)
    exclusions.finish()
    # Exact same source bytes, parser and population as the pinned exhaustive duplicate index.
    prior = seq["overlap"]
    counts = sum((s["counts"] for s in segments), Counter())
    require(counts.total() == seq["counts"]["raw"] and
            sum(counts[k] for k in (*PARTS, "SHORT", "EMBARGO")) == seq["counts"]["eligible"],
            "population")
    report = dict(scope="CANDIDATE_ONLY", policy=RULE, policy_digest=digest(RULE), snapshot=SNAPSHOT,
                  sequence=PIN, inventory=pin, ledger=exclusions.pin, segments=segments,
                  nominal_support=support, unambiguous_only=safe, counts=counts,
                  nominal_failures=failures(support), fail_closed_failures=failures(safe),
                  cross_file_transitions_excluded=seq["candidate_transitions"],
                  exact_overlap_screen=prior, leakage_clearance=False,
                  segment_rule_confirmed=False, partition_created=False, training_allowed=False)
    with output.open("xb") as stream:
        stream.write(canonical(report))
    print(digest(report), counts, failures(support))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "inventory", "ledger", "sequence", "output"):
        parser.add_argument(arg, type=Path)
    scan(**vars(parser.parse_args()))
