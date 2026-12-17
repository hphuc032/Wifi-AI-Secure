"""Read the pinned synthetic package in memory. No model, radio or database."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from src.api import m2_preflight as app
from src.api.awid3_preflight import DATA_SHA, EXPECTED

ARCHIVE = "3b7a0706334b8aa4169b4e5f6af03ad6c2ca03e65f8769234f1ac6554301d764"
STATE = "19c6b235cf5f9a01f8983371e61a99f887d6810767fa2e86228572276def21d5"
RESULT = "e07df10d5bf4ec4e041ebc684a7e0551940a71b1ce66016f536f0c0bc5a9bf95"
PREFIX = "docs/ai/passive_monitoring/wave2/"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def verify(path):
    if not __debug__:
        raise RuntimeError("Run without optimization")
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == ARCHIVE
        with zipfile.ZipFile(stream) as z:
            assert z.testzip() is None and len(set(z.namelist())) == len(z.namelist())
            for prefix, count in [("", 11), (PREFIX, 7)]:
                lines = z.read(prefix + "SHA256SUMS").decode().splitlines()
                pairs = [line.split("  ", 1) for line in lines]
                assert len({name for _, name in pairs}) == len(lines) == count
                for h, name in pairs:
                    assert sha(z.read(name)) == h
            state = z.read("frozen/state.json")
            assert sha(state) == STATE
            s = json.loads(state)
            d = json.loads(z.read(PREFIX + "PREPROCESSING_PARITY_RESULTS.json"))
    assert d["scope"] == "SYNTHETIC OFFLINE" and not d["failures"]
    assert d["data"] == s["code_sha"] == DATA_SHA
    assert d["manifests"] == dict(EXPECTED)
    assert s["fit_scope"] == "TRAIN_ONLY" and s["selector"] == "ALL"
    assert s["count"] == 9703916 and s["class_order"] == app.CLASSES["multiclass"]
    spec = s["spec"]
    assert spec["version"] == "projection/v1" and spec["dtype"] == "<f8"
    assert spec["raw"] == d["raw_order"] == app.RAW
    assert spec["prepared"] == d["prepared_order"] == app.PREPARED
    assert d["state_sha256"] == d["metadata"]["state_sha256"] == STATE
    ids = [f"pair-{i:02}" for i in range(64)] + ["repeat-05"]
    sparse = d["expected_and_observed_sparse"]
    assert list(sparse) == list(d["raw"]) == ids
    x = np.array(list(d["raw"].values()), dtype="<f8")
    assert x.shape == (65, 9) and np.array_equal(x[5], x[-1])
    source = sha(x.tobytes())
    expected = np.zeros((65, 71), dtype="<f8")
    for i, key in enumerate(ids):
        a, b, active, *flags = sparse[key]
        assert 2 <= active < 66 and len(flags) == 5
        expected[i, :2] = a, b
        expected[i, active] = 1
        expected[i, 66:] = flags
    assert sha(expected.tobytes()) == d["expected_sha256"] == d["observed_sha256"] == RESULT
    y = app.transform(x, s)
    assert sha(x.tobytes()) == source and y.shape == expected.shape
    assert y.dtype.str == "<f8" and np.isfinite(y).all()
    assert y.tobytes() == expected.tobytes()
    print(sys.version.split()[0], np.__version__, "input", source)
    print("APP rows", len(y), "delta", np.max(np.abs(y - expected)), "output", RESULT)
    assert len(d["rejected"]) == d["negative"] == 97 and len(d["frames"]) == 11
    for i in range(9):
        bad = x.copy()
        bad[0, i] = np.nan
        for sample in (bad, np.delete(x, i, axis=1)):
            try:
                app.transform(sample, s)
            except ValueError as err:
                assert str(err) == "raw domain"
            else:
                raise AssertionError("missing value accepted")
    print("18 APP missing-value probes rejected")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
