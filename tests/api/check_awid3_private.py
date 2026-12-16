"""Opt-in local checks. Only offline code may access the private bundle."""
from dataclasses import replace
from pathlib import Path
import os

import pytest

from src.api import awid3_adapter as adapter
from src.api import m2_preflight
from src.api.awid3_preflight import EXPECTED, check_metadata, inspect_release, verify_delivery
from src.api.m2_preflight import LIMITS, M2Profile, inspect_snapshot, validate_reference


@pytest.fixture(params=tuple(EXPECTED))
def verifier(request):
    return adapter.AWID3Verifier(Path(os.environ["AWID3_ROOT"]), request.param)


def test_delivery():
    verify_delivery(Path(os.environ["AWID3_ARCHIVE"]), Path(os.environ["AWID3_ROOT"]))


def test_projection_and_native_parity(verifier):
    assert inspect_release(verifier.root, verifier.task) == 257
    result = verifier.qualify()
    assert set(result) == {f"{mode}/{size}" for mode in ("raw", "prepared")
                           for size in (1, 255, 256, 257)}
    assert max(result.values()) <= 1e-7


@pytest.mark.parametrize("name", tuple(sorted(LIMITS)))
def test_mutation_precedes_native_load(verifier, name, monkeypatch):
    from xgboost import XGBClassifier

    monkeypatch.setattr(XGBClassifier, "load_model", lambda *_: pytest.fail("unexpected load"))
    original = m2_preflight.read_file

    def modified(path):
        data = original(path)
        return data + b" " if path.name == name else data

    monkeypatch.setattr(m2_preflight, "read_file", modified)
    with pytest.raises(ValueError):
        verifier.qualify()


def test_owner_fingerprint_binding(verifier, monkeypatch):
    approval = replace(adapter.approval_for(verifier.task), fingerprint="0" * 64)
    monkeypatch.setattr(adapter, "APPROVALS", {verifier.task: approval})
    with pytest.raises(PermissionError, match="FINGERPRINT_MISMATCH"):
        verifier._authorized_snapshot()


def test_wrong_native_probabilities(verifier, monkeypatch):
    from src.models.xgboost_classifier import XGBoost

    original = XGBoost.predict_proba

    def wrong(self, rows):
        scores = original(self, rows)
        return tuple(tuple(0.0 for _ in row) for row in scores)

    monkeypatch.setattr(XGBoost, "predict_proba", wrong)
    with pytest.raises(ValueError, match="prediction metadata|probability parity"):
        verifier.qualify()


@pytest.mark.parametrize("field,value", [
    ("source", "SYNTHETIC"), ("version", "unknown"), ("execution_mode", "OFFICIAL"),
    ("context.task", "other"), ("context.capture_independent", True),
    ("context.sequence_sha256", "0" * 64), ("context.approval_sha256", "0" * 64),
    ("context.state_code_sha", "0" * 40), ("context.evaluation", "TEST"),
    ("context.split", "0" * 64), ("context.dependencies.xgboost", "0"),
    ("state.fit_scope", "ALL"), ("state.selector", "NORMAL_ONLY"),
    ("state.count", 448), ("state.train_sha256", "0" * 64),
    ("class_order", None), ("raw_order", None), ("feature_order", None),
])
def test_inconsistent_metadata(verifier, field, value):
    _, manifest, state, _, _ = verifier._authorized_snapshot()
    *keys, name = field.split(".")
    target = manifest if keys != ["state"] else state
    if target is manifest:
        for key in keys:
            target = target[key]
    target[name] = value if value is not None else target[name][::-1]
    with pytest.raises(ValueError):
        check_metadata(verifier.task, manifest, state)


def test_runtime_fingerprint_before_prediction(verifier, monkeypatch):
    from src.models import verified_replay_bundle
    from src.models.xgboost_classifier import XGBoost

    monkeypatch.setattr(verified_replay_bundle, "loaded_model_sha256", lambda _: "0" * 64)
    monkeypatch.setattr(XGBoost, "predict_proba", lambda *_: pytest.fail("unexpected prediction"))
    with pytest.raises(PermissionError, match="FINGERPRINT_MISMATCH"):
        verifier.qualify()


def test_wrong_native_labels(verifier, monkeypatch):
    from src.models.xgboost_classifier import XGBoost

    monkeypatch.setattr(XGBoost, "predict", lambda _, rows: ["unknown"] * len(rows))
    with pytest.raises(ValueError, match="prediction metadata"):
        verifier.qualify()


def test_wrong_output_or_prepared(verifier):
    _, manifest, state, ref, _ = verifier._authorized_snapshot()
    ref["prepared"][256][0] += 1
    with pytest.raises(ValueError, match="prepared parity"):
        validate_reference(manifest, state, ref)
    ref["probabilities"][0].pop()
    with pytest.raises(ValueError):
        validate_reference(manifest, state, ref)


def test_swap_task(verifier):
    other = next(task for task in EXPECTED if task != verifier.task)
    profile = M2Profile(verifier.root / f"xgb-{other}", verifier.task, EXPECTED[verifier.task])
    with pytest.raises(ValueError, match="manifest digest"):
        inspect_snapshot(profile)


def test_reference_boundary_and_cross_task_retry(verifier, monkeypatch):
    from src.api import awid3_replay
    from src.api.replay_runtime import IdentityMismatch

    execution = awid3_replay.LocalAWID3Config(verifier.root, verifier.task).load()
    pin, _ = execution.pin()
    for mode in ("raw", "prepared"):
        manifest = execution.declaration(mode)
        payload = execution.reference_payload(mode)
        execution.verify_csv(manifest, payload, 257)
        with pytest.raises(ValueError):
            execution.verify_csv(manifest, payload, 256)
        with pytest.raises(ValueError):
            execution.verify_csv(manifest, payload + b" ", 257)
    for change in ({"task": next(t for t in EXPECTED if t != verifier.task)},
                   {"source": "SYNTHETIC"}, {"manifest_sha256": "0" * 64}):
        with pytest.raises(IdentityMismatch):
            execution.restore(pin | change)
    monkeypatch.setattr(awid3_replay, "_REFERENCE_GRANTS", {})
    with pytest.raises(IdentityMismatch):
        execution.restore(pin)
