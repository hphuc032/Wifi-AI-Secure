"""Independently replay byte ranges of the Wave 2 sample. No raw values in evidence."""
import csv
import gzip
import io
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from .source import (CLASSES, HEADER, INDEX, POLICY, RAW, SNAPSHOT, canonical, digest,
                     file_sha, require, sha)
from .transform import BOUNDS


def verify(root, inventory, ledger, release, expected, evidence):
    require(file_sha(release / "manifest.json") == expected, "external pin")
    manifest = json.loads((release / "manifest.json").read_bytes())
    require(manifest["scope"] == "SAMPLE" and manifest["snapshot"] == SNAPSHOT
            and manifest["training_authorized"] is False, "scope")
    require(file_sha(inventory) == RAW["source"]["manifest_sha256"] == manifest["inventory_sha256"]
            and file_sha(ledger) == POLICY["ledger_sha256"] == manifest["ledger_sha256"], "inputs")
    known = {f["path"]: f for f in json.loads(inventory.read_bytes())["files"]}
    paths = {"CSV/6.Kr00k/Kr00k_58.csv", "CSV/11.SSDP/SSDP_148.csv"}
    require({f["path"] for f in manifest["sources"].values()} == paths, "selection")
    files = dict(manifest["files"], **{"manifest.json": expected})
    require((release / "SHA256SUMS").read_bytes() == "".join(
        f"{value}  {key}\n" for key, value in sorted(files.items())).encode(), "checksum list")
    for name, pin in files.items():
        path = release / name
        require(path.resolve().parent == release.resolve() and not path.is_symlink()
                and file_sha(path) == pin, "release file")
    positions = {}
    for line in ledger.open("rb"):
        q = json.loads(line)
        if q["path"] not in paths:
            continue
        sid = digest([SNAPSHOT, q["path"], q["csv_sha256"]])
        key = sid, q["logical_index"]
        require(key not in positions and q["snapshot_id"] == SNAPSHOT
                and q["action"] == "TEMPORARY_QUARANTINE", "ledger")
        positions[key] = (q["byte_offset"], q["byte_length"], q["record_sha256"],
                          q["anomaly_id"], q["raw_label"])
    for item in manifest["shards"]:
        prefix = item["prefix"]
        names = [prefix + ext for ext in (".x.npy", ".y.npy", ".jsonl")]
        require(all(n in files for n in names), "shard membership")
        x, y = [np.load(release / n, allow_pickle=False) for n in names[:2]]
        origins = (release / names[2]).read_bytes().splitlines()
        require(len(origins) == item["rows"] and x.shape == (len(y), 9)
                and x.dtype == "<f8" and y.dtype == "<i8", "arrays")
        for i, (raw, label, data) in enumerate(zip(x, y, origins, strict=True)):
            row = json.loads(data)
            key = row["source"], row["ordinal"]
            require(key not in positions and row["id"] == digest(key), "identity collision")
            positions[key] = (row["offset"], row["length"], row["record_sha256"],
                              None, (raw, label, row["features_sha256"], prefix, i))
    counts = Counter()
    index = []
    with gzip.GzipFile(filename="", fileobj=evidence, mode="wb", mtime=0) as stream:
        for sid, source in sorted(manifest["sources"].items()):
            path = root / source["path"]
            require(path.resolve().is_relative_to(root.resolve()) and
                    all(known[source["path"]][k] == v for k, v in source.items())
                    and file_sha(path) == source["sha256"]
                    and digest([SNAPSHOT, source["path"], source["sha256"]]) == sid, "source")
            totals = Counter()
            with path.open("rb") as inp:
                require(next(csv.reader([inp.readline().decode("utf-8-sig")])) == HEADER, "header")
                for n in range(1, source["logical_records"] + 1):
                    start, length, pin, anomaly, expected_row = positions.pop((sid, n))
                    require(inp.tell() == start, "unaccounted bytes")
                    data = inp.read(length)
                    require(len(data) == length and sha(data) == pin, "record")
                    fields, = csv.reader(io.StringIO(data.decode(), newline=""), strict=True)
                    row = dict(id=digest([sid, n]), source=sid, ordinal=n,
                               offset=start, length=length, sha256=pin)
                    if anomaly is not None:
                        require((fields[-1] if fields else "") == expected_row, "ledger label")
                        row.update(action="quarantined", anomaly_id=anomaly)
                    else:
                        raw, label, features, prefix, i = expected_row
                        tokens = [fields[k] for k in INDEX]
                        require(all(t.isascii() and t.isdecimal() and lo <= int(t) <= hi
                                    for t, (lo, hi) in zip(tokens, BOUNDS, strict=True))
                                and raw.tolist() == list(map(int, tokens))
                                and CLASSES.index(fields[-1]) == label
                                and digest(fields[:-1]) == features, "projection")
                        row.update(action="eligible", shard=prefix, index=i)
                    totals[row["action"]] += 1
                    stream.write(canonical(row) + b"\n")
                require(not inp.read(1), "trailing bytes")
            require(file_sha(path) == source["sha256"], "source mutation")
            index.append(dict(source=sid, **source, counts=totals))
            counts.update(totals)
    m = manifest["counts"]
    require(not positions and counts.total() == m["raw"] and all(
        counts[k] == v for k, v in m.items() if k != "raw"), "row accounting")
    return dict(version="sample-proof/v1", scope="DEVELOPMENT_ONLY", sources=index,
                manifest_sha256=expected, inventory_sha256=manifest["inventory_sha256"],
                ledger_sha256=manifest["ledger_sha256"], counts=m, other_rejected=0)


if __name__ == "__main__":
    root, inventory, ledger, release, pin, output = sys.argv[1:]
    folder = Path(output)
    folder.mkdir()
    with (folder / "records.jsonl.gz").open("xb") as fp:
        result = verify(Path(root), Path(inventory), Path(ledger), Path(release), pin, fp)
    (folder / "source-index.json").write_bytes(canonical(result))
    for name in ("manifest.json", "SHA256SUMS"):
        (folder / name.replace("SHA256SUMS", "SHARD_SHA256SUMS")).write_bytes((Path(release) / name).read_bytes())
    print("Independent sample verification", result["counts"], pin)
