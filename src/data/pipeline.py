"""Audit and transform raw releases without fitting or rewriting source files."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import sqlite3
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import TemporaryDirectory

from .cleaning import CleaningConfig, clean_batch
from .feature_mapping import FeatureMapping
from .feature_schema import FeatureSchema
from .inference_transform import InferenceTransformer
from .inventory import build_inventory, dataset_files
from .loader import iter_csv_batches
from .pickle_loader import PickleRowError, iter_pickle_batches
from .pickle_pipeline import build_pickle_inventory, build_pickle_profile
from .pipeline_config import load_config, read_json
from .preprocessing import RowTransformError
from .profiling import build_profile

PIPELINE_VERSION = "1.0"
CONFIG_ARTIFACTS = ("schema", "mapping", "state", "split_manifest")


class Blocked(ValueError):
    """A required schema or state has not been supplied or approved."""


def _json(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _fingerprint(data):
    return hashlib.sha256(_json(data).encode("utf-8")).hexdigest()


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _write(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(_json(data) + "\n")


def _stable_report(report, dataset_name):
    report.pop("elapsed_seconds", None)
    if "dataset_name" in report:
        report["dataset_name"] = dataset_name
    for entry in report["files"]:
        entry.pop("elapsed_seconds", None)
        entry.get("csv", {}).pop("elapsed_seconds", None)
        # Inventory memory estimates reflect the interpreter and host architecture.
        entry.pop("memory_usage", None)
        entry.get("pickle_metadata", {}).pop("pointer_memory_bytes", None)
    return report


def _check_paths(config):
    if not config.root.is_dir():
        raise ValueError("Raw dataset directory does not exist")
    if config.output.is_relative_to(config.root):
        raise ValueError("Output directory must be outside the raw dataset")
    if config.output.exists():
        raise ValueError("Output directory already exists")
    if not config.output.parent.is_dir():
        raise ValueError("Output parent directory does not exist")


def _snapshot_sources(config, snapshot):
    """Copy source bytes once so all processing stages inspect the same files."""
    snapshot.mkdir()
    identities = set()
    for source in dataset_files(config.root):
        relative = source.relative_to(config.root)
        if source.suffix.lower() == f".{config.input_format}":
            stat = source.stat()
            identity = (stat.st_dev, stat.st_ino)
            if stat.st_ino and identity in identities:
                raise ValueError(f"Aliased data file: {relative.as_posix()}")
            identities.add(identity)
        target = snapshot / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def _inspect(config, staging, manifest):
    options = {"source": config.source, "version": config.version}
    if config.input_format == "csv":
        options.update(encoding=config.encoding, chunk_size=config.chunk_size)
        inventory = build_inventory(config.root, **options)
    else:
        options["label_axis"] = config.label_axis
        inventory = build_pickle_inventory(config.root, **options)
    _write(staging / "inventory.json", _stable_report(inventory, config.source))
    files = inventory["files"]
    selected = [item for item in files if item["format"] == config.input_format]
    manifest["dataset"]["files"] = [{key: entry.get(key) for key in ("path", "size_bytes", "sha256")}
                                   for entry in files]
    manifest["dataset"]["total_bytes"] = sum(entry.get("size_bytes", 0) for entry in files)
    if not selected:
        raise ValueError(f"No {config.input_format.upper()} data files found")
    if any(item.get("errors") or not item.get("sha256") for item in files):
        raise ValueError("Unreadable or invalid inputs; see inventory.json")
    return files, selected, options


def _profile(config, staging, manifest, selected, options):
    if config.input_format == "csv":
        labels = (config.label_column,) if config.label_column else ()
        profile = build_profile(config.root, **options, label_columns=labels, scratch_dir=staging)
    else:
        profile = build_pickle_profile(config.root, **options, scratch_dir=staging)
    _write(staging / "profile.json", _stable_report(profile, config.source))
    profiles = {item["path"]: item for item in profile["files"]}
    if profiles.keys() != {item["path"] for item in selected}:
        raise ValueError("Profile file scope differs from inventory")
    rejected = sum(item.get("malformed_rows", 0) for item in profiles.values())
    manifest["rows"]["rejected"] = rejected
    manifest["dataset"]["profiled_rows"] = sum(item["row_count"] for item in profiles.values())
    for entry in manifest["dataset"]["files"]:
        item = profiles.get(entry["path"])
        entry["profiled_rows"] = item["row_count"] if item else None
        if item is not None:
            entry["status"] = "FAILED" if item.get("errors") or item.get("malformed_rows") else "PROFILED"
        else:
            entry["status"] = "INVENTORIED"
    if any(item.get("errors") or item.get("malformed_rows") for item in profiles.values()):
        raise ValueError("Profile found malformed or unreadable rows; see profile.json for file and line evidence")
    return profiles


def _schema(config, selected, manifest):
    if config.schema is None or not config.schema.is_file():
        raise Blocked("An explicit feature schema is required")
    schema = FeatureSchema.load(config.schema)
    manifest["schema"] = {"sha256": _sha(config.schema), **schema.to_dict()}
    if (schema.dataset_source, schema.dataset_version) != (config.source, config.version):
        raise ValueError("Schema and configured dataset identities differ")
    if config.label_column is not None and config.label_column != schema.label_column:
        raise ValueError("Configured label differs from feature schema")
    if schema.label_column and not schema.label_mapping:
        raise Blocked("Labeled processing requires an explicit label mapping")
    mapping = None
    if config.mapping is not None:
        if config.mapping_sha256 is None:
            raise Blocked("Feature mapping requires an expected SHA-256")
        if _sha(config.mapping) != config.mapping_sha256:
            raise ValueError("Feature mapping checksum mismatch")
        mapping = FeatureMapping.load(config.mapping)
        if mapping.to_schema() != schema:
            raise ValueError("Feature mapping and schema differ")
        manifest["mapping"] = {"sha256": config.mapping_sha256, "version": mapping.mapping_version}
    if config.input_format == "csv":
        for item in selected:
            try:
                schema.validate_columns(item["csv"]["header"])
            except ValueError as error:
                raise ValueError(f"{item['path']}:1: {error}") from error
    else:
        if not mapping or config.label_axis is None:
            raise Blocked("PKL processing requires a checksummed mapping and explicit label_axis")
        if config.label_axis != mapping.label_index:
            raise ValueError("Configured PKL label_axis differs from mapping")
        if len({tuple(item["shape"][1:]) for item in selected}) != 1:
            raise Blocked("Select a single compatible PKL block configuration for transformation")
        for item in selected:
            try:
                mapping.validate_columns([col["value_type_counts"] for col in item["columns"]])
            except ValueError as error:
                raise ValueError(f"{item['path']}: {error}") from error
    if config.mode == "official" and not schema.verified:
        raise Blocked("Official processing needs a verified schema")
    return schema, mapping


def _transformer(config, schema, mapping, manifest, original_config):
    if config.state is None or not config.state.is_file() or config.state_sha256 is None:
        raise Blocked("A fitted preprocessing state and expected SHA-256 are required")
    if config.mode == "official":
        if config.split_manifest is None or not config.split_manifest.is_file() or mapping is None:
            raise Blocked("Official processing requires a DATA-06 manifest and matching feature mapping")
        from .split_preprocessing import load_train_state
        from .splitter import load_manifest

        split = load_manifest(config.split_manifest)
        if split["split_status"] != "PASS" or not split["preprocessing_state"]:
            raise Blocked("Official DATA-06 split or Train-only state is blocked")
        if (split["dataset_name"], split["dataset_version"], split["feature_mapping_version"]) != (
            mapping.dataset, mapping.dataset_version, mapping.mapping_version
        ):
            raise ValueError("DATA-06 dataset or feature mapping version differs")
        ref = split["preprocessing_state"]
        if ((original_config.split_manifest.parent / ref["path"]).resolve() != original_config.state
                or ref["sha256"] != config.state_sha256):
            raise ValueError("Configured state differs from DATA-06 state reference")
        load_train_state(config.state.parent, split, mapping)
        manifest["split_manifest"] = {"sha256": _sha(config.split_manifest), "status": split["split_status"]}
    names = config.model_feature_names
    if names is None:
        names = read_json(config.state)["feature_names"]
    processor = InferenceTransformer(
        config.state, expected_schema=schema, model_feature_names=names,
        mode="official" if config.mode == "official" else "technical", expected_state_sha256=config.state_sha256,
    )
    metadata = processor.state_metadata()
    manifest["preprocessing"] = {
        "sha256": config.state_sha256, "format_version": metadata["format_version"],
        "fit_scope": processor.fit_scope,
        "training_dataset_fingerprint": metadata["fit_metadata"]["training_dataset_fingerprint"],
        "output_feature_names": metadata["feature_names"],
    }
    return processor


def _batches(config, schema, mapping, selected):
    if config.input_format == "csv":
        yield from iter_csv_batches(config.root, schema, config.chunk_size, config.encoding, validate_numeric=False)
    else:
        for item in selected:
            yield from iter_pickle_batches(config.root / item["path"], schema, config.chunk_size,
                                           mapping=mapping, dataset_root=config.root)


def _process(config, staging, manifest, schema, mapping, processor, selected, profiles):
    cleaning = CleaningConfig(schema, config.missing_tokens, config.strip_categories,
                              duplicates="keep", invalid_numeric=config.invalid_numeric)
    per_file = defaultdict(Counter)
    counts = Counter()
    by_feature = defaultdict(Counter)
    stream = _batches(config, schema, mapping, selected)
    try:
        with (staging / "processed.jsonl").open("x", encoding="utf-8", newline="\n") as output:
            output.write(_json({"format_version": PIPELINE_VERSION, "feature_names": manifest["preprocessing"]["output_feature_names"],
                                "label_mapping": schema.label_mapping, "schema_version": schema.schema_version,
                                "mapping_version": schema.metadata.get("mapping_version"),
                                "preprocessing_version": manifest["preprocessing"]["format_version"],
                                "execution_mode": config.mode, "fit_scope": processor.fit_scope}) + "\n")
            while True:
                manifest["active_stage"] = "loading"
                try:
                    batch = next(stream, None)
                except PickleRowError as error:
                    manifest["active_file"] = error.source_file
                    # The loader may have inspected rows buffered in an unyielded batch.
                    manifest["rows"]["read"] += error.row_number - per_file[error.source_file]["read"]
                    manifest["rows"]["rejected"] += 1
                    raise
                if batch is None:
                    break
                manifest["rows"]["read"] += len(batch)
                path = batch[0].provenance.source_file
                manifest["active_file"] = path
                per_file[path]["read"] += len(batch)
                manifest["active_stage"] = "cleaning"
                try:
                    cleaned, report = clean_batch(batch, cleaning)
                except ValueError:
                    manifest["rows"]["rejected"] += 1
                    raise
                for key in ("missing_count", "invalid_numeric_count"):
                    counts[key] += report[key]
                    per_file[path][key] += report[key]
                for key in ("missing_by_column", "invalid_by_column"):
                    by_feature[key].update(report[key])
                manifest["active_stage"] = "transformation"
                try:
                    for record in cleaned:
                        if schema.label_column:
                            try:
                                if record.label is None or not record.label.strip():
                                    raise ValueError("Missing required label")
                                schema.encode_label(record.label)
                            except ValueError as error:
                                p = record.provenance
                                raise ValueError(f"{p.source_file}:{p.row_number}: {error}") from error
                    result = processor.transform_records(cleaned)
                except ValueError as error:
                    manifest["rows"]["rejected"] += 1
                    if isinstance(error.__cause__, RowTransformError):
                        p = cleaned[error.__cause__.row_number - 1].provenance
                        raise ValueError(f"{p.source_file}:{p.row_number}: {error}") from error
                    raise
                manifest["rows"]["processed"] += len(result.features.matrix)
                for key in ("missing", "nan", "invalid", "imputed", "unknown_category"):
                    counts[f"transform_{key}"] += result.features.statistics[key]
                    by_feature[f"transform_{key}"].update(result.features.statistics["by_feature"][key])
                manifest["active_stage"] = "output"
                for row, label, original, provenance in zip(result.features.matrix, result.labels,
                                                            result.original_labels, result.provenance, strict=True):
                    output.write(_json({"x": row, "y": label, "raw_label": original, "source": asdict(provenance)}) + "\n")
                    manifest["rows"]["written"] += 1
                    per_file[path]["written"] += 1
    finally:
        stream.close()
    manifest["active_stage"] = "loading"
    manifest.pop("active_file", None)
    if any(per_file[path]["read"] != item["row_count"] for path, item in profiles.items()):
        raise ValueError("Loaded row counts differ from profile; a source may be empty, aliased or changed")
    if not manifest["rows"]["read"] or len({manifest["rows"][key] for key in ("read", "processed", "written")}) != 1:
        raise ValueError("No input rows or inconsistent processed row counts")
    for name in ("loading", "cleaning", "transformation", "output"):
        manifest["stages"][name] = "PASS"
    manifest["active_stage"] = "validation"
    for entry in manifest["dataset"]["files"]:
        path = entry["path"]
        if path in profiles:
            entry.update(status="PROCESSED", processing=dict(per_file[path]))
    duplicate_key = "duplicate_rows" if config.input_format == "csv" else "duplicate_rows_within_file"
    for path, item in profiles.items():
        per_file[path]["duplicate_rows_within_file"] = item[duplicate_key]
    counts["duplicate_rows_within_files"] = sum(item[duplicate_key] for item in profiles.values())
    quality = {"counts": dict(counts), "by_feature": dict(by_feature), "per_file": dict(per_file),
               "duplicate_policy": "keep; report exact within-file excess from profile",
               "quality_flags_source": "profile.json contains raw per-column or per-group flags"}
    _write(staging / "quality_report.json", quality)
    manifest["quality_counts"] = dict(counts)


def run_pipeline(config):
    """Publish closed artifacts in a new directory, including evidence for blocked runs."""
    _check_paths(config)
    lock = config.output.with_name(f".{config.output.name}.data12.lock")
    with lock.open("x", encoding="utf-8"):
        pass
    try:
        return _execute(config)
    finally:
        lock.unlink()


def _execute(config):
    with TemporaryDirectory(prefix=".data12-", dir=config.output.parent) as directory:
        staging = Path(directory) / "artifacts"
        snapshot = Path(directory) / "source"
        staging.mkdir()
        stable_config = {key: value for key, value in asdict(config).items()
                         if key not in ("root", "output", *CONFIG_ARTIFACTS)}
        artifact_paths = dict.fromkeys(CONFIG_ARTIFACTS)
        for key in CONFIG_ARTIFACTS:
            path = getattr(config, key)
            stable_config[f"{key}_sha256"] = None
            if path is not None and path.is_file():
                private_path = Path(directory) / "config" / key / path.name
                private_path.parent.mkdir(parents=True)
                shutil.copyfile(path, private_path)
                artifact_paths[key] = private_path
                stable_config[f"{key}_sha256"] = _sha(private_path)
        artifact_config = replace(config, **artifact_paths)
        manifest = {
            "pipeline_version": PIPELINE_VERSION, "status": "FAILED", "configuration": stable_config,
            "configuration_sha256": _fingerprint(stable_config),
            "dataset": {"source": config.source, "version": config.version, "format": config.input_format},
            "rows": dict.fromkeys(("read", "processed", "rejected", "written"), 0),
            "stages": dict.fromkeys(("snapshot", "inventory", "profiling", "schema", "state", "loading",
                                    "cleaning", "transformation", "output", "validation"), "NOT_RUN"),
        }
        try:
            manifest["active_stage"] = "snapshot"
            _snapshot_sources(config, snapshot)
            manifest["stages"]["snapshot"] = "PASS"
            snapshot_config = replace(config, root=snapshot)
            manifest["active_stage"] = "inventory"
            files, selected, options = _inspect(snapshot_config, staging, manifest)
            manifest["stages"]["inventory"] = "PASS"
            manifest["active_stage"] = "profiling"
            profiles = _profile(snapshot_config, staging, manifest, selected, options)
            manifest["stages"]["profiling"] = "PASS"
            if config.mode != "inspect":
                manifest["active_stage"] = "schema"
                schema, mapping = _schema(artifact_config, selected, manifest)
                manifest["stages"]["schema"] = "PASS"
                manifest["active_stage"] = "state"
                processor = _transformer(artifact_config, schema, mapping, manifest, config)
                manifest["stages"]["state"] = "PASS"
                _process(snapshot_config, staging, manifest, schema, mapping, processor, selected, profiles)
            manifest["active_stage"] = "validation"
            if ({path.relative_to(config.root).as_posix() for path in dataset_files(config.root)}
                    != {entry["path"] for entry in files}
                    or any(_sha(config.root / entry["path"]) != entry["sha256"] for entry in files)):
                raise ValueError("Source files changed during pipeline execution")
            for key in CONFIG_ARTIFACTS:
                path = getattr(config, key)
                actual = _sha(path) if path is not None and path.is_file() else None
                if actual != stable_config[f"{key}_sha256"]:
                    raise ValueError(f"{key} artifact changed during pipeline execution")
            manifest["stages"]["validation"] = "PASS"
            manifest["status"] = "INSPECTED" if config.mode == "inspect" else "SUCCESS"
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, sqlite3.Error, ImportError) as error:
            status = "BLOCKED" if isinstance(error, Blocked) else "FAILED"
            manifest["status"] = status
            manifest["stages"][manifest["active_stage"]] = status
            message = str(error)
            for key, path in artifact_paths.items():
                if path is not None:
                    message = message.replace(str(path), f"<{key}>").replace(path.as_posix(), f"<{key}>")
            for key in ("root", "output", *CONFIG_ARTIFACTS):
                path = getattr(config, key)
                if path is not None:
                    message = message.replace(str(path), f"<{key}>").replace(path.as_posix(), f"<{key}>")
            message = message.replace(str(snapshot), "<snapshot>").replace(snapshot.as_posix(), "<snapshot>")
            manifest["error"] = {"stage": manifest["active_stage"], "message": message}
            for entry in manifest["dataset"].get("files", ()):
                if entry["path"] == manifest.get("active_file"):
                    entry["status"] = status
            (staging / "processed.jsonl").unlink(missing_ok=True)
            (staging / "quality_report.json").unlink(missing_ok=True)
            manifest["rows"]["written"] = 0
        manifest.pop("active_stage")
        manifest.pop("active_file", None)
        manifest["outputs"] = {path.name: _sha(path) for path in sorted(staging.iterdir()) if path.is_file()}
        manifest["content_sha256"] = _fingerprint(manifest)
        _write(staging / "pipeline_manifest.json", manifest)
        try:
            numpy_version = version("numpy")
        except PackageNotFoundError:
            numpy_version = None
        _write(staging / "run.json", {"created_at": datetime.now(timezone.utc).isoformat(),
                                      "python": platform.python_version(), "numpy": numpy_version,
                                      "pipeline_version": PIPELINE_VERSION})
        if config.output.exists():
            raise ValueError("Output directory already exists")
        os.rename(staging, config.output)
        return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m src.data.cli pipeline", description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--chunk-size", type=int)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config, output_dir=args.output_dir, chunk_size=args.chunk_size)
        if args.dry_run:
            _check_paths(config)
            print(f"DRY RUN ({config.mode}): configuration and paths valid; no processing performed")
            return 0
        manifest = run_pipeline(config)
    except (ValueError, OSError) as error:
        parser.exit(2, f"pipeline: {error}\n")
    print(f"{manifest['status']}: {config.output / 'pipeline_manifest.json'} {manifest['content_sha256']}")
    if "error" in manifest:
        print(f"{manifest['error']['stage']}: {manifest['error']['message']}")
    if args.verbose:
        print(_json(manifest["stages"]))
    return {"SUCCESS": 0, "INSPECTED": 0, "BLOCKED": 3, "FAILED": 1}[manifest["status"]]
