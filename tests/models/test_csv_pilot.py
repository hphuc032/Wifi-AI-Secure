"""Opt-in integration with the pinned DATA checkout, synthetic sources only."""
import os
from pathlib import Path

import numpy as np
import pytest

from src.models.csv_handoff import prepare, verify_package
from src.training.csv_adapter import AI, BINARY, Dataset, dependency, fixture, git
from src.training.csv_pilot import execute, main

pytestmark = pytest.mark.skipif(not os.environ.get("WAVE2_ROOT"), reason="requires WAVE2_ROOT")


@pytest.fixture(scope="module")
def api():
    return dependency(Path(os.environ["WAVE2_ROOT"]))


@pytest.fixture(scope="module")
def pilot(api, tmp_path_factory):
    root = tmp_path_factory.mktemp("pilot")
    view = Dataset(api, *fixture(root, api), root)
    cfg = api.decode((AI / "docs/ai/m2.json").read_bytes())
    for name in ("rf", "xgb", "if"):
        cfg["models"][name]["n_estimators"] = 4
    cfg["models"]["ff"].update(epochs=2, patience=1)
    out = root / "out"
    code = git(AI, "rev-parse", "HEAD")
    summary = execute(view, out, cfg, code)
    return view, cfg, code, out, summary


def test_full_grid(api, pilot):
    view, cfg, code, out, summary = pilot
    assert len(summary) == 14
    for name, entry in summary.items():
        report = api.decode((out / name / "report.json").read_bytes())
        result = report["result"]
        assert result["sample_count"] == 280
        assert result["metadata"]["split"] == view.split_pin
        assert result["class_order"] == list(BINARY if "binary" in name else api.CLASSES)
        assert report["missing_validation"] == [] and entry["comparable"]
        assert 0 <= result["metrics"]["macro_f1"] <= 1
        assert sum(map(sum, result["metrics"]["confusion_matrix"])) == 280
        assert report["predict_ms_per_row"] >= 0
        if "without" in name:
            base = summary[name.removesuffix("-without-type")]
            assert base["selection"] == entry["selection"] and base["state"] == entry["state"]
            assert len(report["features"]) == 7
            assert not any("type" in n or "pair" in n for n in report["features"])
        else:
            assert report["features"] == api.SPECIFICATION["prepared"]
        if "binary" in name and not name.startswith("if-"):
            assert result["metadata"]["training_support"] == {"Normal": 32, "Attack": 32}
        if name.startswith("if-"):
            assert result["metadata"]["training_support"] == {"Normal": 32}
            assert report["calibration"]["normal_support"] == 20
            assert report["calibration"]["comparison"] == ">"
            assert report["calibration"]["empirical_fpr"] <= 0.05
    assert execute(view, out, cfg, code) == summary
    with pytest.raises(ValueError, match="checkpoint identity"):
        execute(view, out, dict(cfg, seed=20), code)


@pytest.mark.parametrize("task", ["binary", "multiclass"])
def test_oracle_no_refit(api, pilot, monkeypatch, task):
    from xgboost import XGBClassifier
    monkeypatch.setattr(XGBClassifier, "fit", lambda *a, **kw: pytest.fail("refit"))
    _, _, _, out, summary = pilot
    name = "xgb-" + task
    ref = api.decode((out / name / "reference.json").read_bytes())
    assert len(ref["raw"]) == 257
    assert verify_package(api, out / name, summary[name]["manifest_sha256"]) <= 1e-7


@pytest.mark.parametrize("file", ["model.ubj", "manifest.json", "state.json", "reference.json"])
def test_identity_before_decode(api, pilot, tmp_path, monkeypatch, file):
    import shutil
    from xgboost import XGBClassifier
    monkeypatch.setattr(XGBClassifier, "load_model", lambda *a: pytest.fail("early decode"))
    _, _, _, out, summary = pilot
    dest = tmp_path / "tamper"
    shutil.copytree(out / "xgb-binary", dest)
    with (dest / file).open("ab") as stream:
        stream.write(b"!")
    with pytest.raises(ValueError, match="digest"):
        verify_package(api, dest, summary["xgb-binary"]["manifest_sha256"])


@pytest.mark.parametrize("key", ["feature_order", "class_order", "raw_order", "model_artifact_sha256"])
def test_manifest_semantics(api, pilot, tmp_path, key):
    import shutil
    dest = tmp_path / "tamper"
    shutil.copytree(pilot[3] / "xgb-multiclass", dest)
    path = dest / "manifest.json"
    m = api.decode(path.read_bytes())
    m[key] = m[key][::-1]
    path.write_bytes(api.canonical(m))
    with pytest.raises(ValueError, match="order|fingerprint"):
        verify_package(api, dest, api.digest(m))


def test_sampling_and_ablation(api, pilot):
    view, _, _, out, _ = pilot
    x, y, selected = view.sample(42, 3)
    assert len(x) == 42 and np.bincount(y).tolist() == [3]*14
    assert view.sample(42, 3)[2] == selected != view.sample(43, 3)[2]
    state = (out / "xgb-multiclass/state.json").read_bytes()
    altered = x.copy()
    altered[:, 2:4] = [3, 15]
    a, _ = prepare(api, x, state, api.sha(state), ablate=True)
    b, _ = prepare(api, altered, state, api.sha(state), ablate=True)
    np.testing.assert_array_equal(a, b)
    with pytest.raises(ValueError):
        prepare(api, a, state, api.sha(state))


@pytest.mark.parametrize("case", ["pin", "permission", "scope", "assignment", "test", "order"])
def test_guard(api, tmp_path, case):
    dest, pin, mapping, split_pin = fixture(tmp_path, api)
    path = mapping.with_name("split.json")
    split = api.decode(path.read_bytes())
    if case == "pin":
        pin = "0" * 64
    elif case in ("permission", "scope"):
        split[case] = "OFFICIAL"
    else:
        data = mapping.read_bytes().splitlines(keepends=True)
        if case == "test":
            data[0] = data[0].replace(b"TRAIN", b"TEST")
        else:
            data.reverse()
        mapping.write_bytes(b"".join(data))
        if case != "assignment":
            split["assignment_sha256"] = api.file_sha(mapping)
    path.write_bytes(api.canonical(split))
    with pytest.raises(ValueError):
        Dataset(api, dest, pin, mapping, api.digest(split), tmp_path)


def test_real_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.argv", ["pilot", "real", "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2 and not (tmp_path / "out").exists()


def test_checkpoint_damage(api, pilot, tmp_path):
    import shutil
    view, cfg, code, out, _ = pilot
    copy = tmp_path / "resume"
    shutil.copytree(out, copy)
    (copy / "xgb-binary/model.ubj").write_bytes(b"bad")
    with pytest.raises(ValueError, match="checkpoint checksum"):
        execute(view, copy, cfg, code)


def test_no_official_permission(api, tmp_path):
    from src.training.csv_adapter import preflight_real
    approval = tmp_path / "request.json"
    approval.write_bytes(api.canonical(dict(data_commit="fake", scope="OFFICIAL")))
    with pytest.raises(ValueError, match="identity"):
        preflight_real(api, approval, "0"*64)
    with pytest.raises(ValueError, match="scope"):
        preflight_real(api, approval, api.file_sha(approval))
