"""Small generated fixtures only. No AWID3 data or training required."""
import csv
import io
import sqlite3

import numpy as np
import pytest

from src.data.awid3_csv_derived import groups, reader, release, transform
from src.data.awid3_csv_derived.lineage import Lineage
from src.data.awid3_csv_derived.source import (
    CLASSES, HEADER, INDEX, ORDER, PREPARED, canonical, file_sha, sha,
)


def encode(row):
    buf = io.StringIO(newline="")
    csv.writer(buf).writerow(row)
    return buf.getvalue().encode()


def frame(label="Normal", length="10"):
    row = [""] * 253 + [label]
    row[0] = 'quoted,"line"\r\nsecond'
    for i, token in zip(INDEX, (length, "3", "2", "8", "1", "0", "1", "0", "1"), strict=True):
        row[i] = token
    return row


def fixture(base, *, header=HEADER, tail=b"", change=None):
    root = base / "input"
    (root / "CSV").mkdir(parents=True)
    inventory, entries = [], []
    for name, rows in [
        ("z", [frame(), frame(length=""), frame(length="NaN"), frame(length="0")]),
        ("a", [[], frame("SDDP")] + [frame(c) for c in CLASSES]),
    ]:
        path = root / "CSV" / (name + ".csv")
        content = bytearray(b"\xef\xbb\xbf" + encode(header))
        for n, row in enumerate(rows, 1):
            data = encode(row)
            if not row or row[-1] == "SDDP":
                entries.append(dict(path="CSV/a.csv", logical_index=n, snapshot_id="SYNTHETIC",
                                    raw_label=row[-1] if row else "", byte_offset=len(content),
                                    byte_length=len(data), record_sha256=sha(data),
                                    action="TEMPORARY_QUARANTINE", policy_version="LABEL_POLICY_V1"))
            content.extend(data)
        path.write_bytes(content + tail)
        inventory.append(dict(path="CSV/" + path.name, size=path.stat().st_size,
                              sha256=file_sha(path), logical_records=len(rows) + bool(tail)))
    for entry in entries:
        entry["csv_sha256"] = inventory[1]["sha256"]
    if change:
        change(entries, inventory)
    ledger = base / "ledger"
    ledger.write_bytes(b"".join(canonical(e) + b"\n" for e in entries))
    manifest = base / "inventory"
    manifest.write_bytes(canonical(dict(scope="SYNTHETIC", files=inventory, ledger_sha256=file_sha(ledger))))
    return root, manifest, ledger


def build(args, target):
    return release.build_dataset(*args, target, synthetic=True, shard_rows=5)


def test_reproducible(tmp_path):
    args = fixture(tmp_path)
    a, b = tmp_path / "one", tmp_path / "two"
    pin = build(args, a)
    assert build(args, b) == build(args, a) == pin
    assert {p.name: p.read_bytes() for p in a.iterdir()} == {p.name: p.read_bytes() for p in b.iterdir()}
    m = release.verify_release(a, pin)
    assert m["counts"] == dict(raw=20, eligible=15, quarantined=2, missing=1, invalid=1, range=1)
    assert m["groups"]["duplicate_rows"] == m["groups"]["repeated_across_sources"] == 1
    assert m["groups"]["conflicting_labels"] == 13
    assert m["groups"]["repeated_adjacent_pairs"] == 12
    assert m["classes"] == list(CLASSES) and m["spec"]["raw"] == list(ORDER)
    assert m["groups"]["status"] == "BLOCKED" and not m["training_authorized"]
    batches = list(release.iter_batches(a, pin, 2))
    assert max(len(y) for _, y, _ in batches) == 2
    assert np.concatenate([y for _, y, _ in batches]).tolist() == [*range(14), 0]
    rows = [o for _, _, origins in batches for o in origins]
    assert len({o["id"] for o in rows}) == 15
    assert rows[0]["ordinal"] == 3 and m["sources"][rows[0]["source"]]["path"] == "CSV/a.csv"
    assert rows[0]["length"] == len(encode(frame()))
    assert rows[0]["record_sha256"] == sha(encode(frame()))
    state = fit([(x, y) for x, y, _ in batches])
    prepared, _ = apply(batches[0][0], state)
    assert prepared.shape == (2, 71)


@pytest.mark.parametrize("tail", [b"\xff\n", b'"unfinished', b"a,b\n", encode(frame("normal")),
                                  encode(frame("SDDP")), b"\n", b"\xef\xbb\xbf\n", b"x\ry\n"])
def test_bad_row(tmp_path, tail):
    with pytest.raises(ValueError):
        build(fixture(tmp_path, tail=tail), tmp_path / "out")
    assert not list(tmp_path.glob(".wave2-*")) and not (tmp_path / "out").exists()


@pytest.mark.parametrize("change", [
    lambda e, f: e[0].update(byte_length=0),
    lambda e, f: e.append(e[0]),
    lambda e, f: e[1].update(record_sha256="0"*64),
    lambda e, f: f[0].update(logical_records=99),
    lambda e, f: f[0].update(sha256="0"*64),
    lambda e, f: e.append(dict(e[0], logical_index=80)),
])
def test_bad_evidence(tmp_path, change):
    with pytest.raises(ValueError):
        build(fixture(tmp_path, change=change), tmp_path / "out")


@pytest.mark.parametrize("action", ["remove", "add", "modify", "header", "ledger", "untrusted"])
def test_inventory(tmp_path, action):
    args = fixture(tmp_path, header=HEADER[::-1] if action == "header" else HEADER)
    path = args[0] / "CSV/a.csv"
    if action == "remove":
        path.unlink()
    if action == "add":
        (path.parent / "extra.csv").touch()
    if action == "modify":
        path.write_bytes(b"!" + path.read_bytes()[1:])
    if action == "ledger":
        args[2].write_bytes(b"")
    with pytest.raises(ValueError):
        release.build_dataset(*args, tmp_path / "out", synthetic=action != "untrusted")


@pytest.mark.parametrize("file", ["manifest.json", "SHA256SUMS", "part-00000000.x.npy",
                                  "part-00000000.y.npy", "part-00000000.jsonl"])
def test_tamper(tmp_path, file):
    target = tmp_path / "out"
    pin = build(fixture(tmp_path), target)
    (target / file).write_bytes(b"broken")
    with pytest.raises(ValueError):
        release.verify_release(target, pin)


def test_rollback(tmp_path, monkeypatch):
    args = fixture(tmp_path)
    target = tmp_path / "out"

    def fail(src, dst):
        assert (src / "SHA256SUMS").is_file() and not dst.exists()
        raise OSError("rename failure")

    monkeypatch.setattr(release.os, "rename", fail)
    with pytest.raises(OSError):
        build(args, target)
    assert not target.exists() and not list(tmp_path.glob(".wave2-*"))


def test_collision_and_groups(tmp_path):
    index = Lineage(tmp_path / "index")
    row = reader.Row(1, 0, 1, "digest", frame())
    try:
        index.add("source", row)
        with pytest.raises(sqlite3.IntegrityError):
            index.add("source", row)
    finally:
        index.db.close()
    with pytest.raises(ValueError, match="overlap"):
        groups.check_split([1], [1])
    with pytest.raises(ValueError, match="BLOCKED"):
        groups.check_split([1], [2])


def test_record_limit(tmp_path, monkeypatch):
    args = fixture(tmp_path)
    monkeypatch.setattr(reader, "LIMIT", 4096)
    with pytest.raises(ValueError, match="record size"):
        build(args, tmp_path / "out")


def fit(batches, **overrides):
    options = dict(names=ORDER, split="TRAIN", scope="SYNTHETIC", selector="ALL",
                   release_id=sha(b"fixture"), split_digest=sha(b"partition"), code_sha="a"*40, seed=42)
    return transform.fit_train(iter(batches), **(options | overrides))


def apply(x, state):
    return transform.transform(x, names=ORDER, state_bytes=state, expected_sha256=sha(state))


def raw():
    return np.array([[10, 0, 2, 8, 1, 0, 1, 0, 1], [20, 0, 2, 8, 0, 0, 1, 0, 0]], dtype="<f8")


def test_normal_only():
    x = raw()
    state = fit([(x, np.zeros(2, dtype="<i8"))], selector="NORMAL_ONLY")
    x[1, :4] = [30, 4, 3, 15]
    prepared, meta = apply(x, state)
    assert prepared.dtype.str == "<f8" and prepared.shape == (2, 71)
    assert np.all(prepared[:, 2:66].sum(axis=1) == 1)
    assert prepared[0, 42] == prepared[1, 65] == 1
    assert PREPARED[42] == "fc_pair_40"
    assert prepared[:, :2].tolist() == [[0, 0], [2, 0]]
    assert meta["constant_drift"] == [0, 1] and meta["unseen_pairs"] == [63]
    np.testing.assert_array_equal(prepared[:, 66:], x[:, 4:])
    with pytest.raises(ValueError):
        apply(prepared, state)
    with pytest.raises(ValueError):
        transform.transform(x, names=ORDER, state_bytes=state + b" ", expected_sha256=sha(state))


@pytest.mark.parametrize("options", [dict(split="Test"), dict(split="Validation"), dict(scope="REAL"),
                                     dict(names=ORDER[::-1]), dict(selector="NORMAL_ONLY"), {}])
def test_no_unsafe_fit(options):
    with pytest.raises(ValueError):
        fit([(raw(), np.array([0, 1], dtype="<i8"))], **options)


@pytest.mark.parametrize("index,token", [(0, ""), (0, "4294967296"), (1, "65536"), (2, "4"),
                                         (3, "16"), (4, "2"), (5, " 1"), (6, "１"), (7, "NaN"),
                                         (8, "0x0"), (1, "-1"), (0, "1.5")])
def test_bad_value(index, token):
    tokens = ["1"] * 9
    tokens[index] = token
    with pytest.raises(transform.InvalidFeature):
        transform.parse(tokens)


def test_bounded_shards(tmp_path, monkeypatch):
    original = release._shard
    observed = []

    def record(folder, number, batch):
        observed.append(len(batch))
        return original(folder, number, batch)

    monkeypatch.setattr(release, "_shard", record)
    release.build_dataset(*fixture(tmp_path), tmp_path / "out", synthetic=True, shard_rows=2)
    assert observed == [2]*7 + [1]


def test_staging_does_not_replace(tmp_path):
    args = fixture(tmp_path)
    target = tmp_path / "out"
    old = build(args, target)
    with pytest.raises(ValueError, match="manifest pin"):
        release.build_dataset(*args, target, synthetic=True, shard_rows=1)
    release.verify_release(target, old)


def test_early_reader(tmp_path):
    args = fixture(tmp_path)
    files, _, _ = release.verify_snapshot(args[0], args[1], synthetic=True)
    stream = reader.iter_records(args[0], files[0])
    assert next(stream).fields == []
    assert next(stream).ordinal == 2
    path = args[0] / files[0].path
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        list(stream)


def test_manifest_schema(tmp_path):
    import json
    from pathlib import Path
    import jsonschema

    target = tmp_path / "out"
    pin = build(fixture(tmp_path), target)
    schema = json.loads((Path(release.__file__).parent / "manifest.schema.json").read_bytes())
    jsonschema.validate(release.verify_release(target, pin), schema)


def test_reject_forged_state():
    state = fit([(raw(), np.zeros(2, dtype="<i8"))], selector="NORMAL_ONLY")
    for bad in (state.replace(b'"minimum":[10.0', b'"minimum":[-1.0'),
                state.replace(b'"count":2', b'"count":2,"count":2'),
                state.replace(b'"seed":42', b'"seed":false')):
        with pytest.raises(ValueError):
            apply(raw(), bad)


def test_invalid_array():
    x = raw()
    state = fit([(x, np.zeros(2, dtype="<i8"))], selector="NORMAL_ONLY")
    for bad in (x.astype(np.float32), x + 0.5, np.full_like(x, np.inf), np.full_like(x, np.nan)):
        with pytest.raises(ValueError):
            apply(bad, state)


def test_contract_does_not_reclassify(tmp_path):
    args = fixture(tmp_path)
    with pytest.raises(ValueError):
        release.build_dataset(*args, tmp_path / "out", sample=["CSV/a.csv"])
    with pytest.raises(ValueError):
        release.build_dataset(*args, args[0] / "out", synthetic=True)


if __name__ == "__main__":
    import sys
    from pathlib import Path
    from tempfile import TemporaryDirectory

    destination = Path(sys.argv[1])
    with TemporaryDirectory() as parent:
        base = Path(parent)
        args = fixture(base)
        expected = build(args, destination)
        second = base / "repeat"
        if build(args, second) != expected or any(
                p.read_bytes() != (second / p.name).read_bytes() for p in destination.iterdir()):
            raise RuntimeError("non-reproducible output")
        manifest = release.verify_release(destination, expected)
        print("SYNTHETIC two independent builds byte-identical", expected, manifest["counts"])
