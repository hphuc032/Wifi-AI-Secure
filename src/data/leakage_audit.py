"""Audit proposed splits against exact and overlapping PKL block content."""

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .capture_provenance import digest, row_hashes
from .feature_mapping import FeatureMapping
from .provenance import BlockProvenance, UNRESOLVED, VERIFIED
from .safe_pickle import read_numeric_pickle


SPLITS = {"train", "validation", "test"}


def audit_split(blocks, label_index, *, minimum_overlap, scratch_dir=None,
                partition_checks=False, strict_labels=False):
    """Consume (split, BlockProvenance, array) records; retain witnesses on disk."""
    if minimum_overlap < 1:
        raise ValueError("minimum_overlap must be positive")
    counts = Counter()
    violations = Counter()
    unknown_capture = 0
    examples = []
    width = None

    with TemporaryDirectory(dir=scratch_dir) as work:
        with closing(sqlite3.connect(Path(work) / "audit.sqlite")) as db:
            db.executescript("""
                CREATE TABLE observed (
                    kind TEXT, key BLOB, split TEXT, file TEXT, block INTEGER,
                    PRIMARY KEY (kind, key)
                ) WITHOUT ROWID;
                CREATE TABLE contexts (
                    kind TEXT, key BLOB, split TEXT, size INTEGER, label BLOB,
                    file TEXT, block INTEGER,
                    PRIMARY KEY (kind, key, split, size, label)
                ) WITHOUT ROWID;
            """)
            for split, provenance, block in blocks:
                if split not in SPLITS:
                    raise ValueError(f"Unknown split: {split}")
                block = np.asarray(block, dtype="<f8")
                if (block.ndim != 2 or len(block) != provenance.block_size
                        or not 0 <= label_index < block.shape[1] or block.shape[1] < 2
                        or (width is not None and width != block.shape[1])):
                    raise ValueError("Invalid block shape or label index")
                if minimum_overlap > len(block):
                    raise ValueError("Overlap window exceeds block length; audit would be incomplete")
                if partition_checks and (not np.isfinite(block[0, label_index])
                                         or not np.all(block[:, label_index] == block[0, label_index])):
                    raise ValueError("Partition audit requires one finite label per block")
                width = block.shape[1]
                counts[split] += 1
                capture = provenance.source_capture_id
                session = provenance.source_session_id
                if (provenance.provenance_status != VERIFIED or not provenance.evidence
                        or not any(isinstance(value, str) and value.strip() for value in (capture, session))):
                    unknown_capture += 1
                rows = row_hashes(np.delete(block, label_index, axis=1))
                location = (split, provenance.source_file, provenance.block_index)
                keys = {
                    "release_block": {json.dumps([
                        provenance.source_dataset, provenance.dataset_version,
                        provenance.source_file, provenance.block_index,
                    ]).encode()},
                    "exact_block": {digest(block)},
                    "same_feature_block": {digest(rows)},
                    "overlap": {
                        digest(rows[start:start + minimum_overlap])
                        for start in range(len(rows) - minimum_overlap + 1)
                    },
                }
                if provenance.provenance_status == VERIFIED:
                    for kind, identity in (("capture", capture), ("session", session)):
                        if identity:
                            keys[kind] = {identity.encode()}
                if provenance.source_sequence_id and provenance.provenance_status != UNRESOLVED:
                    keys["source_sequence"] = {provenance.source_sequence_id.encode()}
                if partition_checks:
                    keys["exact_row"] = {row.tobytes() for row in row_hashes(block)}
                    label = digest(np.asarray([float(block[0, label_index]) or 0.0], dtype="<f8"))
                    contextual = {
                        "conflicting_label": ({row.tobytes() for row in rows}, "label", label),
                        "cross_configuration": (keys["overlap"], "size", len(block)),
                    }
                    for kind, (values, column, value) in contextual.items():
                        witness = None
                        partition_clause = "" if strict_labels and kind == "conflicting_label" else " AND split<>?"
                        for key in sorted(values):
                            if witness is None:
                                bound = (kind, key, value) + ((split,) if partition_clause else ())
                                witness = db.execute(
                                    f"SELECT split, file, block FROM contexts WHERE kind=? AND key=? "
                                    f"AND {column}<>?{partition_clause} ORDER BY split, size, label LIMIT 1",
                                    bound,
                                ).fetchone()
                            db.execute("INSERT OR IGNORE INTO contexts VALUES (?, ?, ?, ?, ?, ?, ?)",
                                       (kind, key, split, len(block), label, *location[1:]))
                        if witness is not None:
                            violations[kind] += 1
                            if len(examples) < 30:
                                examples.append({"kind": kind, "first": list(witness), "conflicting": list(location)})
                for kind, values in keys.items():
                    witness = None
                    for key in sorted(values):
                        previous = db.execute(
                            "SELECT split, file, block FROM observed WHERE kind=? AND key=?",
                            (kind, key),
                        ).fetchone()
                        if previous is None:
                            db.execute("INSERT INTO observed VALUES (?, ?, ?, ?, ?)",
                                       (kind, key, *location))
                        elif previous[0] != split and witness is None:
                            witness = previous
                    if witness is not None:
                        violations[kind] += 1
                        if len(examples) < 30:
                            examples.append({
                                "kind": kind, "first": list(witness), "conflicting": list(location),
                            })
                if sum(counts.values()) % 1024 == 0:
                    db.commit()

    if not counts:
        raise ValueError("Split audit requires at least one assigned block")
    missing_splits = sorted(SPLITS - counts.keys())
    capture_status = "BLOCKED" if unknown_capture or missing_splits else (
        "REJECTED" if violations else "PASS"
    )
    return {
        "decision": "REJECTED" if violations else capture_status,
        "capture_based_split": capture_status,
        "minimum_overlap_rows": minimum_overlap,
        "assigned_blocks_by_split": dict(sorted(counts.items())),
        "missing_splits": missing_splits,
        "blocks_with_unverified_capture_or_session": unknown_capture,
        "conflicting_blocks_by_check": dict(sorted(violations.items())),
        "examples": examples,
        "count_method": ("Per check, subsequent blocks with matching evidence; label conflicts include the same split"
                         if strict_labels else "Per check, subsequent input blocks with a key first observed in another split"),
    }


def assigned_pkl_blocks(root, mapping, assignments):
    """Resolve release-local assignments with no inferred capture identities."""
    root = Path(root).resolve()
    selected = defaultdict(list)
    for entry in assignments:
        selected[entry["source_file"]].append((entry["block_index"], entry["split"]))
    for relative, entries in sorted(selected.items()):
        path = (root / relative).resolve()
        if (not path.is_relative_to(root) or path.suffix.lower() != ".pkl"
                or path.relative_to(root).as_posix() != relative):
            raise ValueError(f"Invalid dataset-relative PKL path: {relative}")
        decoded = read_numeric_pickle(path)
        mapping.validate_columns(decoded.column_kinds)
        if len(decoded.shape) != 3:
            raise ValueError(f"Expected a block array: {relative}")
        cube = np.asarray(decoded.values, dtype="<f8").reshape(decoded.shape)
        for index, split in sorted(entries):
            if type(index) is not int or not 0 <= index < cube.shape[0]:
                raise ValueError(f"Invalid block index: {index!r}")
            provenance = BlockProvenance(
                mapping.dataset, mapping.dataset_version, relative, cube.shape[1], index,
                evidence=("Position in the released PKL array",),
            )
            yield split, provenance, cube[index]
        del cube, decoded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("assignments", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--minimum-overlap", type=int, required=True)
    parser.add_argument("--scratch-dir", type=Path)
    args = parser.parse_args()
    if any(path and path.resolve().is_relative_to(args.dataset.resolve())
           for path in (args.output, args.scratch_dir)):
        parser.error("Output and scratch space must be outside the input dataset")
    mapping = FeatureMapping.load(args.mapping)
    assignments = json.loads(args.assignments.read_bytes())
    report = audit_split(assigned_pkl_blocks(args.dataset, mapping, assignments),
                         mapping.label_index, minimum_overlap=args.minimum_overlap,
                         scratch_dir=args.scratch_dir)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    return 0 if report["decision"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
