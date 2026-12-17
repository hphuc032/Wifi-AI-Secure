import hashlib
import json

import pytest

from src.data.g2_matching import block_positions, compare_position, csv_batches
from src.data.g2_review import METHODS, run
from src.data.splitter import CHECKS


def test_logical_records_and_checksum(tmp_path):
    path = tmp_path / "fixture.csv"
    path.write_bytes(b'a,b\r\n1,"two\nlines"\r\n3,4\r\n')
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    batches = csv_batches(path, sha, ["a", "b"], 1)
    assert next(batches) == [(sha, 1, ["1", "two\nlines"])]
    path.write_bytes(b"changed")
    assert next(batches) == [(sha, 2, ["3", "4"])]
    batches.close()
    with pytest.raises(ValueError, match="CSV_HASH"):
        next(csv_batches(path, sha, ["a", "b"]))


@pytest.mark.parametrize("axes,status", [(0, "NO_MATCH"), (15, "PARTIAL_MATCH"), (16, "EXACT_MATCH")])
def test_axis_mask_and_separate_label(axes, status):
    vector = [1.] * axes + [1.0000000000000002] * (16 - axes)
    result = compare_position([1.] * 16, 1, [("key", vector, 0)], exhaustive=True)
    assert result["status"] == status
    if axes:
        assert sum(result["feature_mask"]) == axes
        assert result["label_equal"] is False


def test_ambiguity_and_incomplete_search():
    vector = [1.] * 16
    candidates = [(1, vector, 0), (2, vector, 1)]
    for rows, complete in [(candidates, True), (candidates[:1], False), ([], True)]:
        result = compare_position(vector, 1, rows, exhaustive=complete)
        assert result["status"] == "UNRESOLVED" and result["source"] is None
    with pytest.raises(ValueError):
        compare_position(vector, 1, [(1, [float("nan")] * 16, 1)])


@pytest.mark.parametrize("size,count", [(50, 4559), (100, 2279), (200, 1139)])
def test_derived_tail(size, count):
    assert block_positions(size, count - 1, size // 2, 114000).stop == 114000
    with pytest.raises(ValueError):
        block_positions(size, count, size // 2, 114000)


def test_bad_archive_never_publishes(tmp_path):
    path = tmp_path / "bad.zip"
    path.write_bytes(b"untrusted")
    with pytest.raises(ValueError, match="HANDOFF_HASH"):
        run(path, tmp_path, tmp_path / "result")
    assert not (tmp_path / "result").exists()


def test_audit_is_blocked_for_every_check():
    from src.data.g2_review import EVIDENCE

    report = json.loads((EVIDENCE / "provenance_audit.json").read_bytes())
    assert set(report["checks"]) == set(METHODS) == set(CHECKS)
    assert report["g2"] == "BLOCKED" and report["verified_groups"] == 0
    assert all(c["status"] == "BLOCKED" and not c["executed"] for c in report["checks"].values())


def test_release_rejects_blocked_split_and_corrupted_member(tmp_path):
    from src.data.g2_pilot import EVIDENCE, digest
    from src.data.g2_release import MEMBERS, check_split, verify_files

    with pytest.raises(ValueError, match="SPLIT_BLOCKED"):
        check_split(EVIDENCE / "split_manifest.json")
    index = tmp_path / "release_checksums.sha256"
    lines = []
    for name in sorted(MEMBERS):
        path = tmp_path / name
        path.write_bytes(b"fixture")
        lines.append(f"{digest(path)}  {name}")
    index.write_text("\n".join(lines), encoding="utf8")
    pin = digest(index)
    assert set(verify_files(tmp_path, pin)) == MEMBERS
    (tmp_path / "feature_schema.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="MEMBER_HASH"):
        verify_files(tmp_path, pin)
    index.write_bytes(b"")
    with pytest.raises(ValueError, match="INDEX_HASH"):
        verify_files(tmp_path, pin)


@pytest.mark.parametrize("partition", ["validation", "test"])
def test_partition_reload_parity_without_fit(tmp_path, monkeypatch, partition):
    from src.data.preprocessing import DataPreprocessor
    from src.data.split_preprocessing import fit_train_state, transform_partition
    from src.data.splitter import DatasetSplitter, SplitConfig, save_manifest
    from test_splitter import fixture, mapping

    rows, features = fixture(), mapping()
    engine = DatasetSplitter(features, SplitConfig(minimum_overlap=2))
    path = tmp_path / "split.json"
    save_manifest(engine.split(rows), path)
    state = tmp_path / "state.json"
    manifest = fit_train_state(engine, path, rows, state)
    before = state.read_bytes()
    monkeypatch.setattr(DataPreprocessor, "fit", lambda *args, **kwargs: pytest.fail("refit"))
    first = list(transform_partition(tmp_path, manifest, features, rows, partition))
    second = list(transform_partition(tmp_path, manifest, features, reversed(rows), partition))
    assert first and [b.features.matrix for b in first] == [b.features.matrix for b in second]
    assert state.read_bytes() == before
