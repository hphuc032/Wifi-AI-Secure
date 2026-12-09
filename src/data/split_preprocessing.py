"""Train-only DATA-07 integration for an audited DATA-06 manifest."""

import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .cleaning import CleanRecord
from .leakage_audit import assigned_pkl_blocks
from .pickle_loader import PickleProvenance
from .preprocessing import DataPreprocessor, PreprocessingConfig
from .provenance import BlockProvenance
from .splitter import PARTITIONS, SplitBlock, _fingerprint, _snapshot, load_manifest, seal, validate_manifest


def _records(block, entry, schema):
    p = block.provenance
    names = schema.input_columns
    for index, row in enumerate(block.values):
        features = {name: float(value) for name, value in zip(names, row, strict=True)
                    if name != schema.label_column}
        provenance = PickleProvenance(
            source_file=p.source_file, row_number=p.block_index * p.block_size + index + 1,
            dataset_source=schema.dataset_source, dataset_version=p.dataset_version,
            block_number=p.block_index + 1, row_in_block=index + 1,
            mapping_version=schema.metadata.get("mapping_version"), block=p,
        )
        yield CleanRecord(features, entry["original_label"], provenance)


def _partition(blocks, manifest, split, mapping):
    if split not in PARTITIONS or manifest["split_status"] != "PASS":
        raise ValueError("Partition access requires a passing split and a valid partition name")
    expected = {(entry["source_file"], entry["block_index"]): entry for entry in manifest["partitions"][split]}
    chosen = [block for block in blocks if block.block_id in expected]
    ordered, entries, _ = _snapshot(chosen, mapping)
    if entries.keys() != expected.keys() or any(
        entries[key] != {k: value for k, value in expected[key].items() if k != "group_id"}
        for key in entries
    ):
        raise ValueError("Partition blocks differ from audited manifest")
    return ordered, entries


def _write_atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as scratch:
        tmp_path = Path(scratch.name)
        scratch.write(data)
    try:
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)


def fit_train_state(splitter, manifest_path, blocks, state_path, config=PreprocessingConfig()):
    """Re-audit persisted assignments, fit Train only, then attach the verified state digest."""
    manifest_path, state_path = Path(manifest_path), Path(state_path)
    manifest = load_manifest(manifest_path)
    if manifest["split_status"] != "PASS" or manifest["preprocessing_state"] is not None:
        raise ValueError("Official fit requires an audited split with no attached state")
    if (state_path.resolve().parent != manifest_path.resolve().parent or
            "experimental" in state_path.name.casefold()):
        raise ValueError("Use a distinct official state beside the manifest")
    blocks = list(blocks)
    splitter.validate(manifest, blocks)
    mapping = splitter.mapping
    schema = mapping.to_schema()
    ordered, entries = _partition(blocks, manifest, "train", mapping)
    processor = DataPreprocessor(schema, config).fit(
        (record.features for block in ordered for record in _records(block, entries[block.block_id], schema)),
        split="train", fit_scope="TRAIN_ONLY",
    )
    state = processor.to_dict()
    payload = (json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    metadata = state["fit_metadata"]
    manifest["preprocessing_state"] = {
        "path": state_path.name, "sha256": hashlib.sha256(payload).hexdigest(),
        "fit_scope": "TRAIN_ONLY", "training_dataset_fingerprint": metadata["training_dataset_fingerprint"],
        "training_row_count": metadata["training_sample_count"],
    }
    seal(manifest)
    validate_manifest(manifest)
    with state_path.open("xb") as stream:
        stream.write(payload)
    try:
        load_train_state(manifest_path.parent, manifest, mapping)
        _write_atomic(manifest_path, (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    except Exception:
        state_path.unlink()
        raise
    return load_manifest(manifest_path)


def load_train_state(directory, manifest, mapping):
    validate_manifest(manifest)
    if manifest["feature_mapping_fingerprint"] != _fingerprint(mapping.to_dict()):
        raise ValueError("Feature mapping differs from audited manifest")
    info = manifest["preprocessing_state"]
    if manifest["split_status"] != "PASS" or not info:
        raise ValueError("No official Train-only state is attached")
    path = Path(directory) / info["path"]
    if path.name != info["path"] or path.resolve().parent != Path(directory).resolve():
        raise ValueError("Official state path must be relative to the manifest directory")
    if hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]:
        raise ValueError("Official preprocessing state checksum mismatch")
    processor = DataPreprocessor.load(path, expected_schema=mapping.to_schema())
    metadata = processor.to_dict()["fit_metadata"]
    if (metadata["fit_scope"] != "TRAIN_ONLY" or info["fit_scope"] != "TRAIN_ONLY"
            or metadata["training_dataset_fingerprint"] != info["training_dataset_fingerprint"]
            or metadata["training_sample_count"] != info["training_row_count"]
            or metadata["training_sample_count"] != manifest["statistics"]["train"]["row_occurrences"]):
        raise ValueError("Official preprocessing state does not match Train metadata")
    return processor


def transform_partition(directory, manifest, mapping, blocks, split):
    """Yield one transformed block at a time using the attached Train state."""
    processor = load_train_state(directory, manifest, mapping)
    ordered, entries = _partition(blocks, manifest, split, mapping)
    for block in ordered:
        yield processor.transform_records(_records(block, entries[block.block_id], processor.schema))


def read_pkl_partition(root, manifest, mapping, split):
    """Read only the selected manifest partition through the safe PKL decoder."""
    validate_manifest(manifest)
    if split not in PARTITIONS or manifest["split_status"] != "PASS":
        raise ValueError("PKL partition access requires a passing manifest and valid partition name")
    if manifest["feature_mapping_fingerprint"] != _fingerprint(mapping.to_dict()):
        raise ValueError("Feature mapping differs from audited manifest")
    root = Path(root).resolve()
    entries = {(item["source_file"], item["block_index"]): item for item in manifest["partitions"][split]}
    checked = {}
    for _, local, values in assigned_pkl_blocks(
        root, mapping, ({**entry, "split": split} for entry in entries.values())
    ):
        key = local.source_file, local.block_index
        entry = entries[key]
        expected = entry["source_sha256"]
        if expected is not None and local.source_file not in checked:
            with (root / local.source_file).open("rb") as stream:
                checked[local.source_file] = hashlib.file_digest(stream, "sha256").hexdigest()
        if expected is not None and checked[local.source_file] != expected:
            raise ValueError(f"Partition source checksum mismatch: {local.source_file}")
        block = SplitBlock(BlockProvenance(**entry["provenance"]), values, expected)
        _, observed, _ = _snapshot([block], mapping)
        if observed[key] != {name: value for name, value in entry.items() if name != "group_id"}:
            raise ValueError("PKL block differs from audited manifest")
        yield block
