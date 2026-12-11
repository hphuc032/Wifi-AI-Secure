"""Read and validate explicit DATA-12 run configuration."""

import json
from dataclasses import dataclass
from pathlib import Path


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON setting")
    return result


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_object)


def _fields(data, required, optional=()):
    if not isinstance(data, dict) or not set(required) <= data.keys() or data.keys() - set(required) - set(optional):
        raise ValueError(f"Expected fields {', '.join(required)}; optional: {', '.join(optional)}")
    return data


def _string(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonblank string")
    return value


def _choice(value, name, choices):
    if value not in choices:
        raise ValueError(f"{name} must be one of {', '.join(choices)}")
    return value


def _sha(value, name):
    value = _string(value, name).lower()
    if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError(f"{name} must be a SHA-256 hex digest")
    return value


@dataclass(frozen=True)
class PipelineConfig:
    source: str
    version: str
    input_format: str
    root: Path
    output: Path
    mode: str
    chunk_size: int
    invalid_numeric: str
    missing_tokens: tuple
    strip_categories: bool
    encoding: str | None
    label_column: str | None
    label_axis: int | None
    schema: Path | None
    mapping: Path | None
    mapping_sha256: str | None
    state: Path | None
    state_sha256: str | None
    split_manifest: Path | None
    model_feature_names: tuple | None


def load_config(path, *, output_dir=None, chunk_size=None):
    path = Path(path).resolve()
    config = _fields(read_json(path), ("pipeline_version", "dataset", "schema", "processing",
                                       "preprocessing", "output"))
    if config["pipeline_version"] != "1.0":
        raise ValueError("Unsupported pipeline configuration version")
    dataset = _fields(config["dataset"], ("source", "version", "format", "root"),
                      ("encoding", "label_column", "label_axis"))
    schema = _fields(config["schema"], ("path",), ("mapping_path", "mapping_sha256"))
    processing = _fields(config["processing"], ("mode", "chunk_size", "invalid_numeric"),
                         ("missing_tokens", "strip_categories"))
    state = _fields(config["preprocessing"], ("state_path",),
                    ("expected_sha256", "split_manifest", "model_feature_names"))
    output = _fields(config["output"], ("directory", "format"))

    def location(value, name):
        return (path.parent / _string(value, name)).resolve() if value is not None else None

    def texts(value, name):
        if not isinstance(value, list):
            raise ValueError(f"{name} must be an array")
        return tuple(_string(entry, name) for entry in value)

    size = processing["chunk_size"]
    if type(size) is not int or size < 1 or (chunk_size is not None and (type(chunk_size) is not int or chunk_size < 1)):
        raise ValueError("chunk_size must be a positive integer")
    mode = _choice(processing["mode"], "mode", ("inspect", "experimental", "official"))
    input_format = _choice(dataset["format"], "input format", ("csv", "pkl"))
    _choice(output["format"], "output format", ("jsonl",))
    strip = processing.get("strip_categories", False)
    if type(strip) is not bool:
        raise ValueError("strip_categories must be boolean")
    encoding, label_column, axis = (dataset.get(key) for key in ("encoding", "label_column", "label_axis"))
    if input_format == "csv" and axis is not None or input_format == "pkl" and (encoding is not None or label_column is not None):
        raise ValueError("label_axis is PKL-only; encoding and label_column are CSV-only")
    if axis is not None and (type(axis) is not int or axis < 0):
        raise ValueError("label_axis must be a nonnegative integer")
    if encoding is not None:
        _string(encoding, "encoding")
    if label_column is not None:
        _string(label_column, "label_column")
    names = state.get("model_feature_names")
    root = location(_string(dataset["root"], "dataset root"), "dataset root")
    output_path = (Path(output_dir).resolve() if output_dir is not None
                   else location(_string(output["directory"], "output directory"), "output directory"))
    return PipelineConfig(
        _string(dataset["source"], "source"), _string(dataset["version"], "version"),
        input_format, root, output_path, mode, chunk_size if chunk_size is not None else size,
        _choice(processing["invalid_numeric"], "invalid_numeric", ("report", "error")),
        texts(processing.get("missing_tokens", []), "missing_tokens"), strip,
        encoding, label_column, axis, location(schema["path"], "schema path"),
        location(schema.get("mapping_path"), "mapping path"),
        _sha(schema["mapping_sha256"], "mapping_sha256") if schema.get("mapping_sha256") is not None else None,
        location(state["state_path"], "state path"),
        _sha(state["expected_sha256"], "expected_sha256") if state.get("expected_sha256") is not None else None,
        location(state.get("split_manifest"), "split manifest"),
        texts(names, "model_feature_names") if names is not None else None,
    )
