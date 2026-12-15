"""Boundary decisions depend exclusively on clocks and frame ordinals."""
from decimal import Decimal
from types import SimpleNamespace

import numpy as np
import pytest

from src.data.awid3_csv_derived import expanded as e


def series(start=0, end=0):
    return [None] + [(i, i//1000, start if start <= i <= end else i, 1)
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
    times = [None] + [(i, Decimal(i), Decimal(i), Decimal(1)) for i in range(1, 8001)]
    times[3] = (changed[0], *map(Decimal, changed[1:]))
    src = SimpleNamespace(path="CSV/sample/test.csv", logical_records=8000, sha256="a"*64)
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
    assert audit["raw9"] == dict(shared_keys=1, repeats=1, conflicting=True, ambiguous_keys=1)
    assert all(audit[k]["shared_keys"] == 0 for k in e.KEYS[:-1])


def test_epoch_plateau_does_not_split_relative_groups():
    times = [None] + [(i, Decimal(1), Decimal(i)/10000, Decimal("0.0001"))
                      for i in range(1, 8001)]
    assert e.precision(times)["qualified"]
    assert e.retained(times) == (5376, 7425, "standard")
    times[-1] = (8000, Decimal(4), Decimal("0.8"), Decimal("0.0001"))
    assert not e.precision(times)["qualified"]


def test_coarse_relative():
    assert not e.precision([None, (1, Decimal(0), Decimal(0), Decimal(0)),
                            (2, Decimal(1), Decimal(1), Decimal(1))])["qualified"]


def test_bound_scope(monkeypatch):
    from src.data.awid3_csv_derived import conditional as c
    item = dict(path="fixture", sha256="a"*64, logical_records=8000)
    sid = e.digest([e.SNAPSHOT, item["path"], item["sha256"]])
    s = dict(item, source_id=sid, frames=8000, cut_after=6400, usable=True,
             first_frame=1, last_frame=8000, timebase="frame.time_relative", clock={},
             last_train=5300, first_validation=7600, reason="expanded",
             precision=dict(qualified=True), embargo=[1100,1199])
    with pytest.raises(ValueError, match="scope"):
        c.verify_segments([s], {sid: item})
    monkeypatch.setattr(c, "GROUP", e.digest([["fixture", "a"*64, 8000]]))
    c.verify_segments([s], {sid: item})
    assert [c.role(i,s) for i in (5300,5301,7599,7600)] == [
        "TRAIN", "EMBARGO", "EMBARGO", "VALIDATION"]
    with pytest.raises(ValueError, match="unsafe"):
        c.verify_segments([dict(s, last_train=5377)], {sid:item})
    with pytest.raises(ValueError, match="excluded"):
        c.verify_segments([dict(s, usable=False)], {sid:item})
    with pytest.raises(ValueError, match="scope"):
        c.verify_segments([dict(s, path="other")], {sid:item})

def test_checkpoint_roundtrip(tmp_path, monkeypatch):
    src = SimpleNamespace(path="sample", sha256=e.sha256(b"data").hexdigest())
    (tmp_path / src.path).write_bytes(b"data")
    sid = e.digest([e.SNAPSHOT, src.path, src.sha256])

    def produce(args):
        (args[-1] / sid).write_bytes(b"record")
        return dict(source_id=sid)

    args = tmp_path, src, None, {}, tmp_path
    monkeypatch.setattr(e, "inspect", produce)
    assert e.checkpoint(args)["source_id"] == sid
    monkeypatch.setattr(e, "inspect", lambda _: pytest.fail("unnecessary scan"))
    assert e.checkpoint(args)["source_id"] == sid
    (tmp_path / sid).write_bytes(b"changed")
    with pytest.raises(ValueError, match="checkpoint"):
        e.checkpoint(args)


def test_expanded_assignment_and_exclusion():
    from src.data.awid3_csv_derived import conditional as c
    n = 8000
    rows = [dict(ordinal=i, source="file", id=e.digest(["file", i])) for i in range(1,n+1)]
    x = np.ones((n, 9))
    y = np.arange(n) % 14
    segments = {"file":dict(frames=n, last_train=5300, first_validation=7501)}
    split = c.summarize([(x,y,rows)], {"file":dict(logical_records=n)}, segments=segments)
    assert sum(split["support"]["TRAIN"].values()) == 5300
    assert sum(split["support"]["VALIDATION"].values()) == 500
    segments["file"].update(last_train=0, first_validation=n+1)
    with pytest.raises(ValueError, match="coverage"):
        c.summarize([(x,y,rows)], {"file":dict(logical_records=n)}, segments=segments)
