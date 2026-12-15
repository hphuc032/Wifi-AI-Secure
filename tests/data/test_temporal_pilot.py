"""Synthetic fixtures only."""
import numpy as np
import pytest

from src.data.awid3_csv_derived.conditional import (
    _freeze, candidate, failures, materialize, summarize, transform_frozen,
)
from src.data.awid3_csv_derived.source import CLASSES, ORDER, digest, sha


def fixture():
    n = 10000
    x = np.array([[i+1, 1, i%4, i%16, 0, 1, 0, 1, 1] for i in range(n)], dtype="<f8")
    y = np.arange(n, dtype="<i8") % len(CLASSES)
    rows = [dict(ordinal=i, source="fixture", id=digest(["fixture", i])) for i in range(1, n+1)]
    return x, y, rows, {"fixture": {"logical_records": n}}


def test_original_frames():
    x, y, rows, sources = fixture()
    split = summarize([(x[100:], y[100:], rows[100:])], sources)
    assert sum(split["support"]["TRAIN"].values()) == 6876
    assert sum(split["support"]["VALIDATION"].values()) == 976

    assert candidate(6976, 10000) == "TRAIN"
    assert candidate(6977, 10000) == candidate(9024, 10000) == "EMBARGO"
    assert candidate(9025, 10000) == "VALIDATION"
    assert candidate(10, 458) == "SHORT"


@pytest.mark.parametrize("name", ["TRAIN", "VALIDATION"])
def test_minima(name):
    support = {"TRAIN": dict.fromkeys(CLASSES, 100), "VALIDATION": dict.fromkeys(CLASSES, 30)}
    assert not failures(support)
    support[name]["RogueAP"] -= 1
    assert "RogueAP" in failures(support)


@pytest.mark.parametrize("part", ["TRAIN", "VALIDATION", "TEST"])
def test_freeze(part):
    x, y, rows, sources = fixture()
    split = summarize([(x, y, rows)], sources)
    def run():
        return _freeze([(part, x[:6976], y[:6976])], split, digest(split), "d"*64, "a"*40, 42)
    if part != "TRAIN":
        with pytest.raises(ValueError, match="TRAIN only"):
            run()
        return
    state = run()
    prepared, _ = transform_frozen(x[-1:], ORDER, state, sha(state))
    assert prepared.shape == (1, 71) and prepared[0, 0] > 1 and prepared[0, 1] == 0
    for value in [np.nan, np.inf, 4.0]:
        x[0, 2] = value
        with pytest.raises(ValueError):
            transform_frozen(x[:1], ORDER, state, sha(state))
    with pytest.raises(ValueError):
        transform_frozen(x[-1:], ORDER, state, "a"*64)
    x[0, 2] = 2
    with pytest.raises(ValueError, match="fingerprint"):
        run()


def test_no_decision():
    with pytest.raises(ValueError, match="decision"):
        materialize(None, None, None, "0"*64, None, None, None)


def test_reuse():
    x, y, rows, sources = fixture()
    rows[-1] = rows[0]
    with pytest.raises(ValueError, match="duplicate"):
        summarize([(x, y, rows)], sources)
