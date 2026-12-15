"""Explicit offline checks. Local inventory hash anchors regression only."""
import os
import shutil
from pathlib import Path

import numpy as np
import pytest

from src.api import m2_preflight as m2

OBSERVED = {
    "binary": "28d4898f34928d67dc6cad2547fd6d3d3d6dbcef3b487879963a392fbb857b50",
    "multiclass": "2d34bef0193001c301b2fa3b5daa5eae21dad57cad0584f816b61472998d6bcd",
}


@pytest.fixture(params=OBSERVED)
def profile(request):
    task = request.param
    root = Path(os.environ["M2_ROOT"]) / f"xgb-{task}"
    return m2.M2Profile(root, task, OBSERVED[task])


def test_projection(profile):
    result = m2.inspect_profile(profile)
    assert result["activation"] == "BLOCKED"
    assert result["projection_rows"] == 257


@pytest.mark.parametrize("size", [1, 255, 256, 257])
def test_boundaries(profile, size):
    _, state, ref = m2.inspect_files(profile)
    raw = m2.matrix(ref["raw"], 9)[:size]
    expected = m2.matrix(ref["prepared"], 71)[:size]
    batches = [m2.transform(raw[i:i + 256], state) for i in range(0, size, 256)]
    np.testing.assert_array_equal(np.vstack(batches), expected)
    if size == 257:
        with pytest.raises(ValueError, match="raw domain"):
            m2.transform(raw, state)


def test_wrong_task_and_pin(profile):
    other = next(t for t in OBSERVED if t != profile.task)
    with pytest.raises(ValueError, match="manifest pin"):
        m2.inspect_profile(m2.M2Profile(profile.directory, profile.task, OBSERVED[other]))
    with pytest.raises(ValueError, match="task/files"):
        m2.inspect_profile(m2.M2Profile(profile.directory, other, profile.manifest_sha256))


@pytest.mark.parametrize("name", sorted(m2.FILES))
def test_tamper(profile, name, tmp_path):
    path = tmp_path / "package"
    path.mkdir()
    for file in m2.LIMITS:
        shutil.copyfile(profile.directory / file, path / file)
    with (path / name).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError, match="internal checksum"):
        m2.inspect_profile(m2.M2Profile(path, profile.task, profile.manifest_sha256))


@pytest.mark.parametrize("key", ["class_order", "raw_order", "feature_order"])
def test_wrong_order(profile, key):
    manifest, state, _ = m2.inspect_files(profile)
    manifest[key].reverse()
    with pytest.raises(ValueError, match="schema"):
        m2.validate_metadata(profile.task, manifest, state)


def test_wrong_scope(profile):
    manifest, state, _ = m2.inspect_files(profile)
    state["fit_scope"] = "ALL"
    with pytest.raises(ValueError, match="provenance"):
        m2.validate_metadata(profile.task, manifest, state)
