"""Adapt a single numeric PKL group to the existing tabular cleaning interface."""

import math
from dataclasses import dataclass
from pathlib import Path

from .feature_schema import FeatureSchema
from .feature_mapping import FeatureMapping
from .inventory import dataset_files
from .loader import CsvRecord, Provenance
from .provenance import BlockProvenance
from .safe_pickle import read_numeric_pickle


class PickleRowError(ValueError):
    """A rejected PKL row and its release-relative coordinates."""

    def __init__(self, source_file, row_number, reason):
        self.source_file = source_file
        self.row_number = row_number
        super().__init__(f"{source_file}:{row_number}: {reason}")


@dataclass(frozen=True)
class PickleProvenance(Provenance):
    block_number: int = 0
    row_in_block: int = 0
    mapping_version: str | None = None
    block: BlockProvenance | None = None


def iter_pickle_batches(group_path, schema: FeatureSchema, chunk_size=4096, *,
                        mapping: FeatureMapping | None = None, dataset_root=None):
    """Yield ordered records using a caller-provided positional schema.

    The group is a single PKL file or a flat directory of files with one block
    length. Provenance coordinates are one-based and local to each input file.
    """
    if chunk_size < 1 or schema.label_column is None:
        raise ValueError("A positive chunk size and explicit label column are required")
    if mapping is not None and schema != mapping.to_schema():
        raise ValueError("Schema differs from feature mapping")
    group = Path(group_path)
    if group.is_file():
        root, paths = group.parent, [group]
    else:
        root = group
        paths = [path for path in dataset_files(root) if path.suffix.lower() == ".pkl"]
    if not paths or any(path.parent != root or path.suffix.lower() != ".pkl" for path in paths):
        raise ValueError("Expected one PKL file or one flat PKL group directory")

    expected_shape = None
    evidence_root = Path(dataset_root).resolve() if dataset_root is not None else root.resolve()
    for path in paths:
        decoded = read_numeric_pickle(path)
        width = decoded.shape[-1]
        block_size = decoded.shape[1] if len(decoded.shape) == 3 else 1
        if mapping is None:
            columns = tuple(f"axis_{index:02d}" for index in range(width))
        else:
            mapping.validate_columns(decoded.column_kinds)
            columns = schema.input_columns
        schema.validate_columns(columns)
        if expected_shape is None:
            expected_shape = decoded.shape[1:]
        elif decoded.shape[1:] != expected_shape:
            raise ValueError(f"Inconsistent PKL block shape: {path.name}")
        batch = []
        relative = path.resolve().relative_to(evidence_root).as_posix()
        label_index = columns.index(schema.label_column)
        integer_label = (
            decoded.column_kinds[label_index]["int"] > 0
            and not any(decoded.column_kinds[label_index][kind] for kind in ("bool", "float"))
        )
        block_provenance = None
        for row_index, offset in enumerate(range(0, len(decoded.values), width)):
            row = decoded.values[offset:offset + width]
            values = {column: "" if math.isnan(value) else repr(value)
                      for column, value in zip(columns, row)}
            label = row[label_index]
            if integer_label and math.isfinite(label):
                values[schema.label_column] = str(int(label))
            block, position = divmod(row_index, block_size)
            if mapping is not None:
                try:
                    schema.encode_label(values[schema.label_column])
                except ValueError as error:
                    raise PickleRowError(relative, row_index + 1, str(error)) from error
                if position == 0:
                    block_provenance = BlockProvenance(
                        mapping.dataset, mapping.dataset_version, relative, block_size, block,
                        evidence=("Position in the released PKL array",),
                    )
            batch.append(CsvRecord(values, PickleProvenance(
                source_file=relative,
                row_number=row_index + 1,
                dataset_source=schema.dataset_source,
                dataset_version=schema.dataset_version,
                block_number=block + 1,
                row_in_block=position + 1,
                mapping_version=mapping.mapping_version if mapping else None,
                block=block_provenance,
            )))
            if len(batch) == chunk_size:
                yield batch
                batch = []
        if batch:
            yield batch
