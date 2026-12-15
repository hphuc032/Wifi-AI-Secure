"""Evidence only. Does not assign rows to partitions or infer capture IDs."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .groups import audit_groups
from .ledger import Ledger
from .lineage import Lineage
from .reader import iter_records
from .source import (CLASSES, HEADER, INDEX, SNAPSHOT, canonical, decode, digest, file_sha,
                     require, verify_snapshot)
from .transform import InvalidFeature, parse

TIME = [HEADER.index("frame." + key) for key in
        ("number", "time_epoch", "time_relative", "time_delta")]
HISTORY = "573ecec4633491a3723ca20351209d78b4dfb53cbd8b38b3258875020dc3c299"


def clock(fields):
    try:
        n, epoch, relative, delta = (Decimal(fields[k]) for k in TIME)
        if all(v.is_finite() for v in (n, epoch, relative, delta)) and n == int(n):
            return int(n), epoch, relative, delta
    except (InvalidOperation, ValueError, IndexError):
        pass
    return None


def issues(left, right):
    if not left or not right:
        return ["missing_clock"]
    flags = []
    if right[0] != left[0] + 1:
        flags.append("frame_discontinuity")
    for i, field in ((1, "epoch"), (2, "relative")):
        if right[i] <= left[i]:
            flags.append(field + ("_tie" if right[i] == left[i] else "_backward"))
    if right[2] - left[2] != right[3]:
        flags.append("relative_delta_mismatch")
    return flags


def scan(root, inventory, ledger, history, output, full):
    require(file_sha(history) == HISTORY, "known boundary evidence pin")
    known = [decode(line) for line in history.read_bytes().splitlines()]
    sources, pin, _ = verify_snapshot(root, inventory)
    records = decode(inventory.read_bytes())["files"]
    sample = {max(records, key=lambda f: f["labels"].get(k, 0))["path"] for k in CLASSES}
    sample.update(known[0][side]["path"] for side in ("left", "right"))
    sample.update(["CSV/6.Kr00k/Kr00k_58.csv", "CSV/11.SSDP/SSDP_148.csv"])
    selected = [s for s in sources if full or s.path in sample]
    require(full or len(selected) == len(sample), "selection")
    quarantine = Ledger(ledger, selected)
    summary, edges = [], {}
    support = Counter()
    total = Counter()
    order = defaultdict(dict)
    with TemporaryDirectory(dir=output.parent) as tmp:
        index = Lineage(Path(tmp) / "seen.db")
        with closing(index.db):
            for source in selected:
                sid = digest([SNAPSHOT, source.path, source.sha256])
                counts, labels, precision, anomalies = Counter(), Counter(), Counter(), Counter()
                chain = sha256()
                prev = first = None
                examples = {}
                for row in iter_records(root, source):
                    counts["raw"] += 1
                    chain.update(bytes.fromhex(digest([sid, row.ordinal])))
                    chain.update(bytes.fromhex(row.checksum))
                    now = clock(row.fields)
                    if now:
                        precision[str(-now[1].as_tuple().exponent)] += 1
                    else:
                        counts["missing_clock"] += 1
                    if row.ordinal == 1:
                        first = now
                    else:
                        for flag in issues(prev, now):
                            anomalies[flag] += 1
                            examples.setdefault(flag, row.ordinal)
                    prev = now
                    label = quarantine.classify(source, row)
                    if label is None:
                        counts["quarantined"] += 1
                        continue
                    try:
                        parse([row.fields[i] for i in INDEX])
                    except InvalidFeature as exc:
                        counts[str(exc)] += 1
                        continue
                    index.add(sid, row)
                    labels[CLASSES[label]] += 1
                    counts["eligible"] += 1
                index.db.commit()
                require(counts["raw"] == counts["eligible"] + counts["quarantined"] +
                        sum(counts[k] for k in ("missing", "invalid", "range")), "accounting")
                total.update(counts)
                support.update(labels)
                prefix, suffix = source.path.rsplit("_", 1)
                number = int(suffix[:-4])
                require(number not in order[prefix], "ambiguous numeric suffix")
                order[prefix][number] = source.path
                edges[source.path] = first, prev
                summary.append(dict(**vars(source), source_id=sid, ordered_digest=chain.hexdigest(),
                                    counts=counts, labels=labels, clock_issues=anomalies,
                                    first_issue_ordinal=examples, epoch_decimal_places=precision,
                                    frame_range=[v[0] if v else None for v in (first, prev)]))
                print(len(summary), source.path, counts["raw"], flush=True)
            quarantine.finish()
            audit = audit_groups(index, unverified_proxies=order)
    boundaries = []
    for series in order.values():
        for n, left in sorted(series.items()):
            if n+1 in series:
                right = series[n+1]
                a, b = edges[left][1], edges[right][0]
                boundaries.append(dict(left=left, right=right, flags=issues(a, b),
                                       epoch_step=str(b[1]-a[1]) if a and b else None,
                                       previously_flagged=any(r["left"]["path"] == left and
                                                              r["right"]["path"] == right for r in known)))
    report = dict(version="sequence-screen/v1", scope="FULL_SCREEN" if full else "PILOT",
                  status="BLOCKED", snapshot=SNAPSHOT, inventory_sha256=pin,
                  ledger_sha256=quarantine.pin, selected=summary, population=len(sources),
                  selection="all" if full else "max raw support per class + first known boundary + real smoke",
                  counts=total, projection_support={k: support[k] for k in CLASSES},
                  historical_boundary_file_sha256=HISTORY, historical_epoch_reversals=len(known),
                  candidate_transitions=boundaries, overlap=audit, partition_created=False,
                  embargo_proposal="each side >=1024 frames and longer than maximum context",
                  ordering="UTF-8 path for scan only; original logical ordinals; numeric suffix proxies only",
                  limitations=["Timestamp precision is lexical only; check timebase and ties before joining.",
                               "No independent groups or approved sequence identity.",
                               "Exact 253 fields and adjacent pairs only for projected rows.",
                               "No partition coverage or cross-boundary leakage clearance."])
    with output.open("xb") as fp:
        fp.write(canonical(report))
    print(total, audit, file_sha(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "inventory", "ledger", "history", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--full", action="store_true")
    scan(**vars(parser.parse_args()))
