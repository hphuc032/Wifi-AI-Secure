"""Offline raw staging. Never creates a training partition or approved release."""
from collections import Counter
from contextlib import closing
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .groups import audit_groups
from .ledger import Ledger
from .lineage import Lineage
from .reader import iter_records
from .source import (CLASSES, INDEX, MODEL, ORDER, PINS, SNAPSHOT, canonical, decode,
                     digest, file_sha, require, safe, sha, verify_snapshot)
from .transform import InvalidFeature, SPECIFICATION, _validate, parse

MAX_ROWS = 8192
STATUS = dict(mode="RAW", execution_mode="EXPERIMENTAL", status="NOT_OFFICIAL",
              training_authorized=False, publisher_authenticity="UNVERIFIED",
              dataset=MODEL["dataset"], format="raw-staging/v1")


def _shard(folder, number, batch):
    prefix = f"part-{number:08d}"
    x, y, origins = zip(*batch, strict=True)
    np.save(folder / (prefix + ".x.npy"), np.asarray(x, dtype="<f8"), allow_pickle=False)
    np.save(folder / (prefix + ".y.npy"), np.asarray(y, dtype="<i8"), allow_pickle=False)
    with (folder / (prefix + ".jsonl")).open("wb") as stream:
        for origin in origins:
            stream.write(canonical(origin) + b"\n")
    return dict(prefix=prefix, rows=len(batch))


def _sums(files):
    return "".join(f"{value}  {name}\n" for name, value in sorted(files.items())).encode()


def _open(folder, expected):
    safe(folder)
    for p in folder.iterdir():
        require(safe(p) and p.is_file(), "invalid output")
    data = (folder / "manifest.json").read_bytes()
    require(sha(data) == expected, "manifest pin")
    m = decode(data)
    require(all(m[k] == v for k, v in STATUS.items()) and m["spec"] == SPECIFICATION
            and m["classes"] == list(CLASSES) and m["pins"] == PINS, "contract")
    names = set()
    for n, shard in enumerate(m["shards"]):
        prefix = f"part-{n:08d}"
        require(shard["prefix"] == prefix and 0 < shard["rows"] <= MAX_ROWS, "shard")
        names.update(prefix + suffix for suffix in (".x.npy", ".y.npy", ".jsonl"))
    require(m["shards"] and m["scope"] in ("SYNTHETIC", "SAMPLE", "INTERNAL")
            and m["training_authorized"] is False and m["groups"]["status"] == "BLOCKED",
            "release scope")
    require(names == m["files"].keys() and
            names | {"manifest.json", "SHA256SUMS"} == {p.name for p in folder.iterdir()},
            "file set")
    require((folder / "SHA256SUMS").read_bytes() ==
            _sums(dict(m["files"], **{"manifest.json": expected})), "checksum index")
    counts = m["counts"]
    require(counts["raw"] == sum(v for k, v in counts.items() if k != "raw")
            and counts["eligible"] == sum(s["rows"] for s in m["shards"]), "accounting")
    return m


def _read(folder, m, shard):
    def checked(suffix):
        name = shard["prefix"] + suffix
        path = folder / name
        require(path.stat().st_size <= 1024 * MAX_ROWS, "shard limit")
        data = path.read_bytes()
        require(sha(data) == m["files"][name], "shard checksum")
        return data
    x, y = (np.load(BytesIO(checked(s)), allow_pickle=False) for s in (".x.npy", ".y.npy"))
    origins = [decode(line) for line in checked(".jsonl").splitlines()]
    _validate(x, ORDER)
    require(y.dtype == "<i8" and y.shape == (len(x),) and len(x) == len(origins) == shard["rows"]
            and x.flags.c_contiguous and ((0 <= y) & (y < len(CLASSES))).all(), "shard shape")
    for item in origins:
        require(item["source"] in m["sources"] and item["id"] == digest([item["source"], item["ordinal"]]),
                "lineage")
    return x, y, origins


def verify_release(folder, expected):
    """Require an externally retained manifest SHA, not a self-attestation."""
    m = _open(folder, expected)
    seen = Counter()
    for shard in m["shards"]:
        _, y, _ = _read(folder, m, shard)
        seen.update(CLASSES[i] for i in y)
    require(dict(seen) == m["labels"], "label accounting")
    return m


def iter_batches(folder, expected, batch_size=256):
    require(type(batch_size) is int and batch_size > 0, "batch size")
    m = verify_release(folder, expected)
    for shard in m["shards"]:
        x, y, origins = _read(folder, m, shard)
        for i in range(0, len(y), batch_size):
            sl = slice(i, i + batch_size)
            yield x[sl], y[sl], origins[sl]


def build_dataset(root: Path, inventory: Path, ledger: Path, target: Path, *,
                  archive=None, synthetic=False, sample=(), shard_rows=1024):
    """Return manifest SHA. Input and destination must be disjoint, locally controlled."""
    require(type(shard_rows) is int and 1 <= shard_rows <= MAX_ROWS, "shard size")
    require(not target.resolve().is_relative_to(root.resolve()) and not target.is_symlink(),
            "unsafe target")
    files, pin, fixture_pin = verify_snapshot(root, inventory, sample=sample, synthetic=synthetic)
    if synthetic:
        require(fixture_pin, "fixture ledger required")
    else:
        from .source import RAW
        require(archive and file_sha(archive) == RAW["source"]["archive_sha256"], "archive pin")
    snapshot = pin if synthetic else SNAPSHOT
    exclusions = Ledger(ledger, files, "SYNTHETIC" if synthetic else snapshot,
                        fixture_pin if synthetic else None)
    scope = "SYNTHETIC" if synthetic else ("SAMPLE" if sample else "INTERNAL")
    sources = {digest([snapshot, s.path, s.sha256]): vars(s) for s in files}
    require(len(sources) == len(files), "source collision")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent, prefix=".wave2-") as temp:
        folder = Path(temp) / "release"
        folder.mkdir()
        counts = Counter(raw=0, eligible=0, quarantined=0, missing=0, invalid=0, range=0)
        labels = Counter()
        batch, shards = [], []
        index = Lineage(Path(temp) / "lineage.sqlite")
        with closing(index.db):
            for source, sid in zip(files, sources, strict=True):
                for row in iter_records(root, source):
                    counts["raw"] += 1
                    label = exclusions.classify(source, row)
                    if label is None:
                        counts["quarantined"] += 1
                        continue
                    try:
                        values = parse([row.fields[i] for i in INDEX])
                    except InvalidFeature as exc:
                        counts[str(exc)] += 1
                        continue
                    batch.append((values, label, index.add(sid, row)))
                    labels[CLASSES[label]] += 1
                    counts["eligible"] += 1
                    if len(batch) == shard_rows:
                        shards.append(_shard(folder, len(shards), batch))
                        batch.clear()
                index.db.commit()
            exclusions.finish()
            if batch:
                shards.append(_shard(folder, len(shards), batch))
            groups = audit_groups(index)
        require(shards, "empty projection")
        if scope == "INTERNAL":
            require(counts["raw"] == 36962899 and counts["quarantined"] == 49396, "coverage")
        require(file_sha(inventory) == pin and file_sha(ledger) == exclusions.pin,
                "evidence changed during staging")
        verify_snapshot(root, inventory, sample=sample, synthetic=synthetic)
        hashes = {p.name: file_sha(p) for p in folder.iterdir()}
        manifest = dict(STATUS, scope=scope, snapshot=snapshot, inventory_sha256=pin,
                        ledger_sha256=exclusions.pin, sources=sources, spec=SPECIFICATION,
                        pins=PINS, classes=CLASSES, groups=groups, counts=counts, labels=labels,
                        shards=shards, shard_rows=shard_rows, files=hashes)
        data = canonical(manifest)
        expected = sha(data)
        (folder / "manifest.json").write_bytes(data)
        hashes["manifest.json"] = expected
        (folder / "SHA256SUMS").write_bytes(_sums(hashes))
        verify_release(folder, expected)
        if target.exists():
            verify_release(target, expected)
        else:
            os.rename(folder, target)
        return expected
