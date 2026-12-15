"""Explicit pytest target. Only the independently pinned archive is accepted."""
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from ai_handoff import receive
from check_ai_compatibility import (
    test_corrupt_export_never_enables_replay,
    test_reject_drift_after_prefix,
    test_vector_comparison_rejects_column_swap_with_same_winner,
    verify_replay,
)
from src.alerts.rules import AlertPolicy
from src.api.replay_runtime import ReplayRuntimeConfig
from src.data.preprocessing import DataPreprocessor
from src.models.xgboost_classifier import XGBoost
from test_replay_runtime import (
    test_bad_startup_disables_only_replay,
    test_identity_change_before_batch_and_on_guard_exit,
    test_prepared_order_and_incomplete_stored_pin,
    test_runtime_parity_and_retry,
)


@pytest.fixture
def handoff(tmp_path):
    root = tmp_path / "verified"
    root.mkdir()
    pin, raw, prepared, reference = receive(Path(os.environ["APP_AI_ZIP"]), root)
    policy = AlertPolicy(
        model_name=pin.identity.model_name, model_version=pin.identity.model_version,
        known_labels=pin.class_order, label_rules=(), anomaly_rule=None,
        confidence_calibrated=False,
    )
    config = ReplayRuntimeConfig(root / pin.artifact_file, root / "manifest.json",
                                 root / "mapping.json", root / "state.json", policy)
    with (
        patch.object(XGBoost, "fit", side_effect=AssertionError("fit")),
        patch.object(DataPreprocessor, "fit", side_effect=AssertionError("refit")),
        patch.object(DataPreprocessor, "fit_transform", side_effect=AssertionError("refit")),
    ):
        yield config, pin, dict(raw_input=raw, prepared=prepared,
                                expected_predictions=reference["records"],
                                expected_probabilities=reference["probabilities"]), "zip"


@pytest.fixture
def runtime(handoff):
    config, _, ref, _ = handoff
    return config, ref["raw_input"], ref["expected_predictions"]


@pytest.mark.parametrize("size", [255, 256, 257, 1024])
def test_delivered_vectors(handoff, tmp_path, monkeypatch, size):
    config, pin, ref, kind = handoff
    case = {key: values[:size] for key, values in ref.items()}
    verify_replay((config, pin, case, kind), tmp_path, monkeypatch)
