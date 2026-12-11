"""Strict, streaming CSV loader with record-level provenance."""

import csv
from dataclasses import dataclass
from pathlib import Path

from .feature_schema import FeatureSchema
from .inventory import csv_encoding, dataset_files, read_error
from .profiling import value_kind


@dataclass(frozen=True)
class Provenance:
    source_file: str
    row_number: int
    dataset_source: str | None = None
    dataset_version: str | None = None
    capture_id: str | None = None


@dataclass(frozen=True)
class CsvRecord:
    values: dict[str, str]
    provenance: Provenance


def iter_csv_batches(dataset_path, schema: FeatureSchema | None = None, chunk_size=4096,
                     encoding=None, *, dataset_source=None, dataset_version=None,
                     capture_ids=None, validate_numeric=True):
    """Yield lists of records. Row numbers are starting physical lines, including the header."""
    if type(chunk_size) is not int or chunk_size < 1:
        raise ValueError("chunk_size must be a positive integer")
    path = Path(dataset_path)
    if path.is_file() and path.suffix.lower() == ".csv":
        root, paths = path.parent, [path]
    elif path.is_dir():
        root = path
        paths = [item for item in dataset_files(root) if item.suffix.lower() == ".csv"]
    else:
        raise ValueError(f"Expected a CSV file or dataset directory: {path}")
    if not paths:
        raise ValueError(f"No CSV files found: {path}")
    source = dataset_source if dataset_source is not None else getattr(schema, "dataset_source", None)
    version = dataset_version if dataset_version is not None else getattr(schema, "dataset_version", None)
    if schema and (source != schema.dataset_source or
                   schema.dataset_version is not None and version != schema.dataset_version):
        raise ValueError("Dataset identity does not match schema")
    capture_ids = {} if capture_ids is None else capture_ids
    seen_files = set()
    for file in paths:
        relative = file.relative_to(root).as_posix()
        line = 1
        try:
            stat = file.stat()
            identity = (stat.st_dev, stat.st_ino) if stat.st_ino else file.resolve()
            if identity in seen_files:
                continue
            seen_files.add(identity)
            with file.open(encoding=csv_encoding(file, encoding), newline="") as stream:
                reader = csv.reader(stream, strict=True)
                header = next(reader, [])
                if not header or any(not col.strip() for col in header) or len(header) != len(set(header)):
                    raise ValueError("Missing, blank or duplicate header columns")
                if schema:
                    schema.validate_columns(header)
                batch = []
                line = reader.line_num + 1
                for row in reader:
                    if len(row) != len(header):
                        raise ValueError(f"Expected {len(header)} fields, got {len(row)}")
                    values = dict(zip(header, row))
                    if schema and validate_numeric:
                        for col in schema.numeric_features:
                            if value_kind(values[col]) in {"text", "nonfinite"}:
                                raise ValueError(f"Invalid numeric feature {col!r}")
                    batch.append(CsvRecord(values, Provenance(relative, line, source, version,
                                                              capture_ids.get(relative))))
                    line = reader.line_num + 1
                    if len(batch) == chunk_size:
                        yield batch
                        batch = []
                if batch:
                    yield batch
        except (OSError, ValueError, LookupError, csv.Error) as error:
            raise ValueError(f"{relative}:{line}: {read_error(error)}") from error
