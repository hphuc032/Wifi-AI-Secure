from array import array

import pytest

from src.data.g2_pilot import check_csv, digest, metadata, stitch


def windows():
    return array("d", [v for label in (0, 1) for k in range(4)
                       for v in ([k + 2 * label] * 16 + [label])])


def test_overlap_preserves_propagated_label_transition():
    stream, counts, transitions = stitch(windows(), 4, 2)
    assert list(stream) == [i for i in range(6) for _ in range(16)]
    assert counts == {"0": 1, "1": 1}
    assert transitions == [1]


@pytest.mark.parametrize("axis", range(16))
def test_overlap_requires_each_axis(axis):
    data = windows()
    data[68 + axis] += 1
    with pytest.raises(ValueError, match="FEATURE_OVERLAP"):
        stitch(data, 4, 2)


def test_label_must_be_constant():
    data = windows()
    data[-1] = 0
    with pytest.raises(ValueError, match="BLOCK_LABEL"):
        stitch(data, 4, 2)


def test_csv_logical_record_and_hash(tmp_path):
    path = tmp_path / "example.csv"
    path.write_bytes(b'a,Label\n"one\ntwo",Normal\n')
    item = dict(sha256=digest(path), labels_valid_width={"Normal": 1}, parsed_records=1)
    check_csv(path, item, ["a", "Label"])
    path.write_bytes(b"a,Label\none\n")
    with pytest.raises(ValueError, match="CSV_HASH"):
        check_csv(path, item, ["a", "Label"])
    item["sha256"] = digest(path)
    with pytest.raises(ValueError, match="CSV_WIDTH"):
        check_csv(path, item, ["a", "Label"])


def test_changed_handoff(tmp_path):
    (tmp_path / "AWID3_CSV_INVENTORY.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="HANDOFF_HASH"):
        metadata(tmp_path, "AWID3_CSV_INVENTORY")


def test_csv_provenance_and_change(tmp_path, monkeypatch):
    import io
    import json
    from src.data import g2_pilot as pilot

    path = tmp_path / "fixture.csv"
    path.write_bytes(b'a,Label\n"x\ny",Normal\nz,Deauth\n')
    item = dict(path=path.name, sha256=digest(path), header_id="fixture",
                labels_valid_width={"Normal": 1, "Deauth": 1}, parsed_records=2)
    with pytest.raises(ValueError, match="CSV_HEADER"):
        check_csv(path, item, ["b", "Label"])
    out = io.StringIO()
    check_csv(path, item, ["a", "Label"], out)
    rows = list(map(json.loads, out.getvalue().splitlines()))
    assert [r["record_index"] for r in rows] == [1, 2]
    assert [r["label"] for r in rows] == ["Normal", "Deauth"]
    for row in rows:
        assert row["csv_sha256"] == item["sha256"] and row["source_file"] == path.name
        assert row["header_id"] == "fixture" and row["provenance_status"] == "UNRESOLVED"
        assert all(row[key] is None for key in pilot.SOURCE_FIELDS)
    hashes = iter([item["sha256"], "changed"])
    monkeypatch.setattr(pilot, "digest", lambda p: next(hashes))
    with pytest.raises(ValueError, match="CSV_CHANGED"):
        check_csv(path, item, ["a", "Label"])


def test_pkl_integrity(tmp_path, monkeypatch):
    from src.data import g2_pilot as pilot
    from test_safe_pickle import numeric_array_pickle

    path = tmp_path / "fixture.pkl"
    item = dict(path=path.name, shape=[1, 2, 17], sha256="wrong")
    mapping = pilot.FeatureMapping.load(pilot.EVIDENCE / "feature_mapping.json")

    def load():
        return pilot.load_window(tmp_path, item, 2, mapping)

    with pytest.raises(ValueError, match="MISSING"):
        load()
    path.write_bytes(numeric_array_pickle((1, 2, 17), ([0.] * 16 + [0]) * 2))
    with pytest.raises(ValueError, match="PKL_HASH"):
        load()
    item["sha256"] = digest(path)
    assert len(load()[0]) == 32
    item["shape"] = [1, 2, 16]
    with pytest.raises(ValueError, match="PKL_SHAPE"):
        load()
    path.write_bytes(numeric_array_pickle((1, 2, 17), [0.] * 34))
    item.update(sha256=digest(path), shape=[1, 2, 17])
    with pytest.raises(ValueError, match="PKL_DTYPE"):
        load()
    hashes = iter([item["sha256"], "changed"])
    monkeypatch.setattr(pilot, "digest", lambda p: next(hashes))
    with pytest.raises(ValueError, match="PKL_CHANGED"):
        load()
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / path.name).touch()
    with pytest.raises(ValueError, match="DUPLICATE"):
        load()


@pytest.mark.parametrize("mismatch", [False, True])
def test_cli_publication(tmp_path, monkeypatch, mismatch):
    import gzip
    import json
    import sys
    from src.data import g2_pilot as pilot

    matrix = dict(mapping_sha256=digest(pilot.EVIDENCE / "feature_mapping.json"),
                  data_inventory_sha256=digest(pilot.EVIDENCE / "inventory.json"),
                  pkl=[dict(path=f"{b}_1_attack.pkl", shape=[1, b, 17], sha256="fixture",
                            adjacent_pairs=0, feature_half_overlap=0, feature_and_label_half_overlap=0,
                            labels_by_block={"0": 1}) for b in (50, 100, 200)])
    monkeypatch.setattr(pilot, "metadata", lambda *args: matrix)

    def fake_csv(root, csv_root, records):
        records.write('{}\n')
        return []

    def fake_window(root, item, size, mapping):
        return array("d", [int(mismatch and size == 200)] * 16), {"0": 1}, []

    monkeypatch.setattr(pilot, "normalize", fake_csv)
    monkeypatch.setattr(pilot, "load_window", fake_window)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["pilot", "--out", str(out), "--handoff", ".",
                                     "--pkl-root", ".", "--csv-root", "."])
    if mismatch:
        with pytest.raises(SystemExit) as error:
            pilot.main()
        assert error.value.code == 2
        assert list(out.iterdir()) == [out / "report.json"]
    else:
        pilot.main()
        with gzip.open(out / "records.jsonl.gz") as f:
            assert f.read() == b"{}\n"
        blocks = list(map(json.loads, (out / "blocks.jsonl").read_text().splitlines()))
        assert len(blocks) == 3
        assert all(b["feature_mapping_version"] == "1.0" and b["dataset_id"]
                   and all(b[k] is None for k in pilot.SOURCE_FIELDS) for b in blocks)
    report = json.loads((out / "report.json").read_text())
    assert report["error"] == ("CROSS_SIZE_SEQUENCE" if mismatch else None)
    assert report["g2"] == "BLOCKED" and report["candidate_count"] is None
    assert set(report["matching"].values()) == {"NOT_RUN"}
    with pytest.raises(SystemExit) as error:
        pilot.main()
    assert error.value.code == 2
    assert json.loads((out / "report.json").read_text()) == report
