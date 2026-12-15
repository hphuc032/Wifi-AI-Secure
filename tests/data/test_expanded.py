"""Boundary decisions depend exclusively on clocks and frame ordinals."""
from types import SimpleNamespace

import numpy as np
import pytest

from src.data.awid3_csv_derived import expanded as e


def series(start=0, end=0):
    return [None] + [(i, start if start <= i <= end else i, i, 1)
                     for i in range(1, 8001)]


def test_nominal_only():
    assert e.retained(series(6400, 6401)) == (5376, 7425, "standard")


def test_complete_crossing():
    times = series(5300, 7500)
    assert e.retained(times) == (5299, 7501, "expanded")
    assert e.retained(times) == e.retained(times.copy())
    seg = dict(last_train=5299, first_validation=7501)
    assert {e.side(i, seg) for i in range(5300, 7501)} == {"EXCLUDED"}
    assert e.side(5299, seg) == "TRAIN"
    assert e.side(7501, seg) == "VALIDATION"


def test_no_validation():
    assert e.retained(series(5000, 8000)) == (0, 8001, "empty_after_tie")


def test_short():
    assert e.retained(series()[:5121]) == (0, 5121, "short")


@pytest.mark.parametrize("changed,expected", [
    ((3, 0, 3, 1), "epoch_backward"),
    ((4, 3, 3, 1), "frame_discontinuity"),
    ((3, 3, 0, 1), "relative_backward"),
])
def test_exclude_fault(monkeypatch, tmp_path, changed, expected):
    times = series()
    times[3] = changed
    src = SimpleNamespace(path="sample", logical_records=8000, sha256="a"*64)
    monkeypatch.setattr(e, "iter_records", lambda *_: (
        SimpleNamespace(ordinal=i, checksum="b"*64, fields=t) for i,t in enumerate(times) if i))
    monkeypatch.setattr(e, "clock", lambda x: x)
    monkeypatch.setattr(e.Ledger, "classify", lambda *_: None)
    s = e.inspect((None, src, None, {}, tmp_path))
    assert s["reason"] == "discontinuity" and not s["usable"] and s["clock"][expected]


def test_label_independent():
    times = series(5000, 7600)
    def assign(labels):
        return e.retained([None] + [t for t, _ in zip(times[1:], labels)])
    assert assign(range(8000)) == assign(reversed(range(8000))) == (4999, 7601, "expanded")


def test_projection_overlap_distinct_from_record(tmp_path):
    a = np.zeros(2, dtype=e.DT)
    a["side"], a["label"] = [1, 2], [1, 0]
    for key in ("id", "record", "fields253"):
        a[key][1] = b"x"*32
    a.tofile(tmp_path / "fake")
    audit = e.overlap(tmp_path, [dict(source_id="fake")])
    assert audit["raw9"] == dict(shared_keys=1, repeats=1, conflicting=True)
    assert all(audit[k]["shared_keys"] == 0 for k in e.KEYS[:-1])
