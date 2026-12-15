"""Offline synthetic comparison and optional export. Never select a winner here."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from src.models.feature_fusion_input import FEATURE_NAMES
from src.models.model_artifact import load_verified_replay_bundle, save_model_artifact
from src.models.verified_replay_bundle import VerifiedBundleIdentity, loaded_model_sha256
from src.training.comparison import compare_validation
from src.training.train import TrainingConfig
from src.training.validation import Split, validate_git_sha


LABELS = ("Normal", *(f"Synthetic class {i}" for i in range(1, 14)))
FIXTURE = "synthetic-14-v1"


def _write(path, value):
    path.write_bytes(json.dumps(value, sort_keys=True, allow_nan=False, indent=2).encode() + b"\n")


def _digest(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def synthetic_inputs(seed):
    """Independent seeded streams with label-conditioned signal and overlapping noise."""
    def draw(stream, repeats):
        rng = np.random.default_rng(stream)
        indices = rng.permutation(np.tile(np.arange(14), repeats))
        raw = rng.normal(0, 0.35, size=(len(indices), 16))
        raw[np.arange(len(indices)), indices] += 1
        return raw, tuple(LABELS[i] for i in indices)

    train, validation = np.random.SeedSequence(seed).spawn(2)
    return draw(train, 24), draw(validation, 10)


def _export(root, family, model, raw, expected):
    mapping, state = root / "mapping.json", root / "state.json"
    artifact = root / f"{family}.model"
    manifest = root / "manifest.json"
    digest = save_model_artifact(artifact, model)
    pin = VerifiedBundleIdentity(
        family, FIXTURE, loaded_model_sha256(model), "1.0", _digest(mapping),
        2, "2", _digest(state), "EXPERIMENTAL", "1.0",
    )
    # A candidate for server-side review. Never use this from a replay request.
    _write(manifest, dict(
        asdict(pin), model_family=family, artifact_file=artifact.name,
        artifact_file_sha256=digest, feature_order=FEATURE_NAMES, class_order=LABELS,
        feature_dtype="float64", training_source="synthetic", training_evidence=None,
    ))
    bundle = load_verified_replay_bundle(
        artifact, manifest_path=manifest, mapping_path=mapping, state_path=state,
    )
    bundle.verify_identity(pin)
    prepared = bundle.transform_raw(raw, feature_names=FEATURE_NAMES)
    records = bundle.predict_transformed(prepared)
    if (tuple(r["predicted_label"] for r in records) != expected
            or any(r.get("confidence") is not None for r in records)
            or records != bundle.predict_raw(raw, feature_names=FEATURE_NAMES)):
        raise ValueError("exported model differs from the evaluated classifier")
    # Exercise the public API across two full chunks and a one-row tail.
    probe = raw[np.arange(513) % len(raw)]
    chunks = [bundle.predict_raw(probe[i:i+256], feature_names=FEATURE_NAMES)
              for i in range(0, len(probe), 256)]
    if [r for batch in chunks for r in batch] != [records[i % len(raw)] for i in range(513)]:
        raise ValueError("replay batch prediction mismatch")
    _write(root / "probe.json", dict(source="SYNTHETIC", execution_mode="EXPERIMENTAL",
                                    raw_input=raw[:3].tolist(), feature_order=FEATURE_NAMES,
                                    expected_predictions=records[:3]))
    return dict(family=family, model_version=pin.model_version, chunk_rows=[len(b) for b in chunks],
                manifest_sha256=_digest(manifest),
                artifact_file_sha256=digest, model_artifact_sha256=pin.model_artifact_sha256,
                artifact_bytes=artifact.stat().st_size, verified_rows=len(records))


def run_synthetic(output: Path, *, seed: int, git_sha: str, export_family: str | None):
    """Fit once, compare all classifiers, optionally package one explicitly requested family."""
    from src.data.feature_mapping import FeatureMapping, MappedFeature
    from src.data.preprocessing import DataPreprocessor, PreprocessingConfig

    validate_git_sha(git_sha)
    config = TrainingConfig(FEATURE_NAMES, LABELS, seed)
    if export_family not in (None, "xgboost", "feedforward"):
        raise ValueError("no approved export path for this family")
    if export_family == "feedforward" and os.getenv("WIFI_AI_RUNTIME_PROFILE") != "full-regression":
        raise ValueError("FeedForward is restricted to offline full-regression")
    if output.exists():
        raise FileExistsError(output)
    (raw_train, y_train), (raw_val, y_val) = synthetic_inputs(seed)
    codes = {str(i): i for i in range(len(LABELS))}
    mapping = FeatureMapping(
        "SYNTHETIC", "synthetic:" + FIXTURE, "1", "1.0", 16, 16, "axis_16",
        tuple(MappedFeature(i, name, "float64", "synthetic") for i, name in enumerate(FEATURE_NAMES)),
        codes, dict(zip(codes, LABELS, strict=True)), "synthetic fixture labels",
    )
    processor = DataPreprocessor(mapping.to_schema(), PreprocessingConfig(scaling="min_max"))
    processor.fit(raw_train, feature_names=FEATURE_NAMES, split="train", fit_scope="EXPERIMENTAL")

    def prepare(raw, labels):
        result = processor.transform(raw, feature_names=FEATURE_NAMES)
        return Split(result.matrix, labels, result.feature_names)

    train = prepare(raw_train, y_train)
    validation = prepare(raw_val, y_val)
    fitted = {}

    def capture(name, model, predictions):
        if name == export_family:
            fitted[name] = model, predictions

    report = compare_validation(
        config=config, train=train, validation=validation, normal_label=LABELS[0],
        git_sha=git_sha, train_ids=tuple(f"train-{i}" for i in range(len(y_train))),
        validation_ids=tuple(f"validation-{i}" for i in range(len(y_val))),
        fixture_version=FIXTURE, target_fpr=0.1, min_normal_support=10,
        benchmark_repeats=2, on_evaluated=capture,
    )
    with TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp) / "candidate"
        root.mkdir()
        mapping.save(root / "mapping.json")
        processor.save(root / "state.json")
        package = None
        if export_family is not None:
            model, predictions = fitted[export_family]
            package = _export(root, export_family, model, raw_val, predictions)
        report["metadata"].update(
            execution_mode="EXPERIMENTAL", fit_scope="EXPERIMENTAL",
            preprocessing="min_max_synthetic_train_only", calibration="NOT_CALIBRATED",
            mapping_sha256_lf=_digest(root / "mapping.json"),
            preprocessing_sha256_lf=_digest(root / "state.json"),
            training_source="synthetic", selected_model=None, package=package,
            fixture_rows_per_class={"train": 24, "validation": 10},
            training_dataset_fingerprint=processor.to_dict()["fit_metadata"]["training_dataset_fingerprint"],
        )
        _write(root / "validation.json", report)
        root.rename(output)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--export-family", choices=("xgboost", "feedforward"))
    run_synthetic(**vars(parser.parse_args()))
