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
