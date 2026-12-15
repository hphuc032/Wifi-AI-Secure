"""Exercise the conditional consumer entirely in memory on synthetic features."""
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from src.training import conditional_xgb as pilot
from src.training.csv_adapter import AI, dependency, git
from src.training.csv_pilot import execute
from src.models.xgboost_classifier import XGBoost


@pytest.mark.parametrize("weights", [[1.0], [1, 0], [1, -1], [1, float("nan")]])
def test_weight_domain(weights):
    with pytest.raises(ValueError, match="weights"):
        XGBoost(("x",), ("Normal", "Attack")).fit([[1], [2]], ["Normal", "Attack"],
                                                 seed=42, sample_weight=weights)


def test_conditional_consumer(tmp_path, monkeypatch):
    root = Path(os.environ["WAVE2_ROOT"])
    if git(root, "rev-parse", "HEAD") != pilot.DATA_PILOT:
        pytest.skip("requires isolated conditional DATA checkout")
    api = dependency(root)
    from src.data.awid3_csv_derived import conditional as data
    from src.data.awid3_csv_derived.temporal import PIN

    tag = "SYNTHETIC_TEST_ONLY"
    monkeypatch.setattr(data, "SOURCE", tag)
    monkeypatch.setattr(pilot, "SOURCE", tag)
    monkeypatch.setattr(pilot, "reviewed", lambda pin: pin == "TEST_DOUBLE")
    n = 8000
    x = np.array([[100+i, i % 60, i % 4, i % 16, 0, 1, 0, 1, 0] for i in range(n)], dtype="<f8")
    y = np.arange(n, dtype="<i8") % 14
    rows = [dict(ordinal=i, source="fixture", id=api.digest(["fixture", i])) for i in range(1, n+1)]
    sources = {"fixture": dict(logical_records=n)}
    mapping = tmp_path / "fixture.jsonl"
    with mapping.open("wb") as stream:
        split = data.summarize([(x, y, rows)], sources, stream)
    release = api.digest(["synthetic"])
    split_pin = api.digest(split)
    frozen = data._freeze([("TRAIN", x[:5376], y[:5376])], split, split_pin,
                          release, pilot.DATA_PILOT, 42)

    def batches(folder, pin, size=256):
        for j in range(0, n, size):
            yield x[j:j+size], y[j:j+size], rows[j:j+size]

    # Test the post-authorization interface without creating any owner record.
    class Controlled(pilot.Approved):
        def __init__(self):
            self.api = SimpleNamespace(**vars(api))
            self.api.verify_release = lambda *_: {"sources": sources}
            self.api.iter_batches = batches
            self.folder, self.pin = tmp_path, release
            self.segments = {"fixture": dict(frames=n, last_train=5376, first_validation=7425)}
            self.owner_pin, self.mapping = "TEST_DOUBLE", mapping
            self.split_pin, self.split = split_pin, dict(assignment_sha256=split["assignments"])
            self.state, self.state_pin = frozen, api.sha(frozen)
            self.provenance = dict(source=tag, evaluation="EXPLORATORY", approval_sha256=self.owner_pin,
                                   sequence_sha256=PIN, capture_independent=False)

    view = Controlled()
    cfg = api.decode((AI / "docs/ai/m2.json").read_bytes())
    cfg["models"]["xgb"]["n_estimators"] = 3
    cfg["max_per_class"] = 110
    with pytest.raises(ValueError, match="insufficient sampled TRAIN support"):
        view.sample(42, 99)
    retained, ids, _ = view.sample(42, 110)
    assert np.all(np.diff(retained[:, 0]) > 0)
    assert np.bincount(ids).tolist() == [110] * 14
    dest = tmp_path / "experiments"
    code = git(AI, "rev-parse", "HEAD")
    result = execute(view, dest, cfg, code)
    assert len(result) == 2
    for key, item in result.items():
        report = api.decode((dest / key / "report.json").read_bytes())
        assert report["result"]["sample_count"] == 576
        assert report["result"]["metadata"]["source"] == tag
        if "without" not in key:
            manifest = api.decode((dest / key / "manifest.json").read_bytes())
            assert manifest["source"] == tag and report["max_delta"] <= 1e-7
            assert item["manifest_sha256"] == api.digest(manifest)
        if "binary" in key:
            assert report["result"]["metadata"]["positive_weight"] == 1/13
    monkeypatch.setattr(XGBoost, "fit", lambda *a, **kw: pytest.fail("refit"))
    assert execute(view, dest, cfg, code) == result
    with pytest.raises(ValueError, match="checkpoint identity"):
        execute(view, dest, dict(cfg, seed=44), code)
    mapping.write_bytes(b"bad")
    with pytest.raises(ValueError, match="partition pin"):
        view.sample(42, 110)
