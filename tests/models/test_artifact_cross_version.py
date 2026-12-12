"""Compare pre-existing fitted synthetic artifacts without fitting any model."""
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from src.models.feedforward import FeedForward
from src.models.model_artifact import (
    TrustedModelManifest, load_verified_replay_bundle, save_model_artifact,
)
from src.models.random_forest import RandomForest
from src.models.verified_replay_bundle import BundleVerificationError, VerifiedReplayBundle
from src.models.xgboost_classifier import XGBoost

SCORE_ATOL = 1e-6


@pytest.mark.parametrize("family", ["random_forest", "xgboost", "feedforward"])
def test_existing_fitted_artifact_cross_version(family):
    directory = os.environ.get("WIFI_AI_PREFITTED_FIXTURES")
    if not directory:
        pytest.skip("set WIFI_AI_PREFITTED_FIXTURES to approved pre-existing fitted artifacts")
    from src.data.preprocessing import DataPreprocessor

    root = Path(directory) / family
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        pytest.fail(f"missing approved fitted fixture for {family}")
    manifest = TrustedModelManifest.read(manifest_path)
    reference = json.loads((root / "reference.json").read_bytes())
    assert manifest.model_family == family
    assert reference["fixture_kind"] == "PREFITTED_SYNTHETIC"
    assert reference["baseline_versions"] == {"torch": "2.8.0+cpu", "skops": "0.13.0"}
    assert reference["artifact_file_sha256"] == manifest.artifact_file_sha256
    assert reference["model_artifact_sha256"] == manifest.identity.model_artifact_sha256
    assert reference["preprocessing_sha256"] == manifest.identity.preprocessing_state_sha256
    assert reference["class_order"] == list(manifest.class_order)
    assert reference["feature_order"] == list(manifest.feature_order)
    raw = np.asarray(reference["raw_input"], dtype=np.float64)
    expected = reference["expected_predictions"]
    assert len(raw) == len(expected) and len(raw) > 256
    assert len({record["predicted_label"] for record in expected}) > 1

    artifact = root / manifest.artifact_file
    assert sha256(artifact.read_bytes()).hexdigest() == manifest.artifact_file_sha256
    with (patch.object(RandomForest, "fit", side_effect=AssertionError("fit")),
          patch.object(XGBoost, "fit", side_effect=AssertionError("fit")),
          patch.object(FeedForward, "fit", side_effect=AssertionError("fit")),
          patch.object(DataPreprocessor, "fit", side_effect=AssertionError("fit")),
          patch.object(DataPreprocessor, "fit_transform", side_effect=AssertionError("fit"))):
        bundle = load_verified_replay_bundle(
            artifact, manifest_path=manifest_path, mapping_path=root / "mapping.json",
            state_path=root / "state.json",
        )
        assert bundle.verify_identity(manifest.identity) == manifest.identity
        assert tuple(bundle.preprocessing_metadata["feature_names"]) == manifest.feature_order
        assert bundle.preprocessing_metadata["fit_metadata"]["fit_scope"] == "EXPERIMENTAL"
        result = bundle.transform_raw(raw, feature_names=manifest.feature_order)
        assert result.metadata == bundle.preprocessing_metadata
        assert json.loads(json.dumps(result.metadata)) == reference["preprocessing_metadata"]
        assert bundle.predict_transformed(result) == expected
        assert bundle.predict_raw(raw, feature_names=manifest.feature_order) == expected
        chunked = [record for start in range(0, len(raw), 256)
                   for record in bundle.predict_raw(raw[start:start + 256],
                                                    feature_names=manifest.feature_order)]
        assert chunked == expected
        # The APP API returns labels. Inspect scores on the exact verified runtime in this test.
        with bundle.verified_batch(manifest.identity):
            model = bundle._predictor._model
            assert model.class_order == manifest.class_order
            assert model.feature_names == manifest.feature_order
            current = np.asarray(model.predict_proba(result.matrix))
            chunks = np.concatenate([
                model.predict_proba(result.matrix[start:start + 256])
                for start in range(0, len(raw), 256)
            ])
        baseline = np.asarray(reference["expected_probabilities"])
        assert current.shape == chunks.shape == baseline.shape == (len(raw), len(manifest.class_order))
        np.testing.assert_allclose(current, baseline, rtol=0, atol=SCORE_ATOL)
        np.testing.assert_allclose(chunks, current, rtol=0, atol=SCORE_ATOL)
        print(f"{family}: baseline max abs error={np.max(np.abs(current - baseline)):.9g}, "
              f"chunk max abs error={np.max(np.abs(chunks - current)):.9g}")

        unfitted = type(model)(manifest.feature_order, manifest.class_order)
        with pytest.raises(BundleVerificationError, match="unfitted"):
            VerifiedReplayBundle.load(
                root / "mapping.json", root / "state.json", model=unfitted,
                expected=manifest.identity, model_training_source="synthetic",
            )


@pytest.mark.parametrize("adapter", [RandomForest, XGBoost, FeedForward])
def test_unfitted_artifact_export_rejected(adapter, tmp_path):
    artifact = tmp_path / "unfitted.model"
    with pytest.raises(ValueError):
        save_model_artifact(artifact, adapter(("feature_00",), ("Normal", "Synthetic")))
    assert not artifact.exists()
