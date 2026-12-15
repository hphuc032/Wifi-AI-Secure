"""No raw records required to test boundary semantics or proof refusal."""
from decimal import Decimal

import pytest

from src.data.awid3_csv_derived.sequence_evidence import TIME, clock, issues
from src.data.awid3_csv_derived.source import HEADER, canonical, sha
from src.data.awid3_csv_derived.verify_sample import verify


def frame(n, epoch, relative, delta):
    fields = [""] * len(HEADER)
    for key, value in zip(TIME, (n, epoch, relative, delta), strict=True):
        fields[key] = str(value)
    return clock(fields)


def test_decimal_boundary():
    a = frame(100000, "1608306390.004014", "10", "0")
    b = frame(100001, "1608306390", "10.000001", "0.000001")
    assert b[1] - a[1] == Decimal("-0.004014")
    assert issues(a, b) == ["epoch_backward"]


def test_ties_reset_and_missing():
    a = frame(2, 3, 4, 0)
    assert issues(a, frame(3, 3, 4, 0)) == ["epoch_tie", "relative_tie"]
    assert issues(a, frame(1, 5, 2, 0)) == [
        "frame_discontinuity", "relative_backward", "relative_delta_mismatch"]
    assert issues(a, clock([])) == ["missing_clock"]


@pytest.mark.parametrize("bad", ["NaN", "", "inf", "null"])
def test_invalid_clock(bad):
    assert frame(1, bad, 3, 1) is None


def test_fail_before_using_unpinned_manifest(tmp_path):
    data = canonical({"scope": "INTERNAL"})
    (tmp_path / "manifest.json").write_bytes(data)
    with pytest.raises(ValueError, match="external pin"):
        verify(None, None, None, tmp_path, "0"*64, None)
    with pytest.raises(ValueError, match="scope"):
        verify(None, None, None, tmp_path, sha(data), None)
