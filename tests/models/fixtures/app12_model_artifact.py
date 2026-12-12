"""Generate a disposable SYNTHETIC / EXPERIMENTAL replay fixture."""
import argparse
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import distributions
import json
from pathlib import Path

import numpy as np

from src.models.feature_fusion_input import FEATURE_NAMES
from src.models.model_artifact import save_model_artifact
from src.models.random_forest import RandomForest, RandomForestConfig
from src.models.verified_replay_bundle import VerifiedBundleIdentity, loaded_model_sha256
from src.models.xgboost_classifier import XGBoost, XGBoostConfig
from src.training.validation import Split


def build_fixture(directory: Path, family: str = "xgboost", *, cross_version=False):
    """Create local test artifacts and a reference prediction from the pre-export adapter."""
    from src.data.feature_mapping import FeatureMapping, MappedFeature
    from src.data.preprocessing import DataPreprocessor, PreprocessingConfig

    mapping_path, state_path = directory / "mapping.json", directory / "state.json"
    codes = {str(i): i for i in range(14)}
    labels = ("Normal", *(f"Synthetic class {i}" for i in range(1, 14)))
    mapping = FeatureMapping(
        "SYNTHETIC", "synthetic:app12-loader-fixture", "1", "1.0", 16, 16, "axis_16",
        tuple(MappedFeature(i, name, "float64", "synthetic") for i, name in enumerate(FEATURE_NAMES)),
        codes, dict(zip(codes, labels)), "synthetic fixture labels",
    )
    mapping.save(mapping_path)
    rng = np.random.default_rng(72)
    rows = rng.random((56, 16))
    if cross_version:
        rows *= 0.05
        rows[np.arange(len(rows)), np.arange(len(rows)) % len(labels)] += 0.9
    processor = DataPreprocessor(mapping.to_schema(), PreprocessingConfig(scaling="min_max"))
    processor.fit(rows[:42], feature_names=FEATURE_NAMES, fit_scope="EXPERIMENTAL")
    processor.save(state_path)
    features = processor.transform(rows, feature_names=FEATURE_NAMES).matrix
    class_order = labels[::-1]
    if family == "feedforward":
        from src.models.feedforward import FeedForward, FeedForwardConfig

        config = (FeedForwardConfig(epochs=30, patience=30, batch_norm=True)
                  if cross_version else FeedForwardConfig(epochs=2))
        model = FeedForward(FEATURE_NAMES, class_order, config)
        model.fit(Split(tuple(features[:42]), labels * 3, FEATURE_NAMES),
                  Split(tuple(features[42:]), labels, FEATURE_NAMES), seed=72)
    else:
        model = (RandomForest(FEATURE_NAMES, class_order, RandomForestConfig(n_estimators=5))
                 if family == "random_forest" else
                 XGBoost(FEATURE_NAMES, class_order, XGBoostConfig(n_estimators=5)))
        model.fit(features[:42], labels * 3, seed=72)

    artifact = directory / f"{family}.model"
    artifact_digest = save_model_artifact(artifact, model)

    def json_digest(path):
        return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

    pin = VerifiedBundleIdentity(
        family, "synthetic-v1", loaded_model_sha256(model), "1.0",
        json_digest(mapping_path), 2, "2", json_digest(state_path), "EXPERIMENTAL", "1.0",
    )
    manifest = dict(asdict(pin), model_family=family, artifact_file=artifact.name,
                    artifact_file_sha256=artifact_digest, feature_order=FEATURE_NAMES,
                    feature_dtype="float64", class_order=class_order, training_source="synthetic",
                    training_evidence=None)
    manifest_path = directory / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    raw = rng.random((513, 16))
    if cross_version:
        raw *= 0.05
        raw[np.arange(len(raw)), np.arange(len(raw)) % len(labels)] += 0.9
    prepared = processor.transform(raw, feature_names=FEATURE_NAMES)
    expected = [
        dict(predicted_label=label, model_name=family, model_version=pin.model_version)
        for label in model.predict(prepared.matrix)
    ]
    (directory / "probe.json").write_text(json.dumps({
        "source": "SYNTHETIC", "execution_mode": "EXPERIMENTAL",
        "feature_order": FEATURE_NAMES, "raw_input": raw[:3].tolist(),
        "expected_predictions": expected[:3],
    }, indent=2), encoding="utf-8")
    if cross_version:
        if len({record["predicted_label"] for record in expected}) < 2:
            raise AssertionError(f"{family} reference needs at least two predicted classes")
        (directory / "reference.json").write_text(json.dumps({
            "fixture_kind": "PREFITTED_SYNTHETIC",
            "baseline_versions": {d.name: d.version for d in distributions()
                                  if d.name in ("torch", "skops")},
            "artifact_file_sha256": artifact_digest,
            "model_artifact_sha256": pin.model_artifact_sha256,
            "feature_order": FEATURE_NAMES, "class_order": class_order,
            "preprocessing_sha256": pin.preprocessing_state_sha256,
            "preprocessing_metadata": prepared.metadata,
            "raw_input": raw.tolist(), "expected_predictions": expected,
            "expected_probabilities": model.predict_proba(prepared.matrix),
        }, allow_nan=False), encoding="utf-8")
    return artifact, manifest_path, mapping_path, state_path, raw, expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--family", choices=("random_forest", "xgboost", "feedforward"),
                        default="xgboost")
    parser.add_argument("--cross-version", action="store_true")
    args = parser.parse_args()
    args.directory.mkdir(parents=True)
    build_fixture(args.directory, args.family, cross_version=args.cross_version)
