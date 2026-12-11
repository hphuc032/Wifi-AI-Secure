"""Inventory and profile numeric NumPy object-array pickles without unpickling."""

from __future__ import annotations

import hashlib
import math
import re
import sqlite3
import struct
import sys
import zipfile
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .inventory import dataset_files
from .safe_pickle import UnsafePickleError, read_numeric_pickle


BLOCK_DIRECTORY = re.compile(r"w_(\d+)_rows", re.IGNORECASE)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _shape_details(shape: tuple[int, ...]) -> dict:
    if len(shape) == 3:
        samples, sequence_length, columns = shape
        return {
            "shape": list(shape),
            "sample_count": samples,
            "sequence_length": sequence_length,
            "row_count": samples * sequence_length,
            "column_count": columns,
            "feature_count": None,
            "label_column": None,
            "label_axis": None,
        }
    rows, columns = shape
    return {
        "shape": list(shape),
        "sample_count": rows,
        "sequence_length": None,
        "row_count": rows,
        "column_count": columns,
        "feature_count": None,
        "label_column": None,
        "label_axis": None,
    }


def _column_dtype(kinds: dict[str, int]) -> str:
    present = sum(kinds.get(name, 0) for name in ("bool", "int", "float"))
    if not present:
        return "missing"
    types = sum(kinds.get(name, 0) > 0 for name in ("bool", "int", "float"))
    if types > 1:
        return "mixed_numeric"
    if kinds.get("nonfinite_float", 0):
        return "numeric_with_nonfinite"
    for name in ("bool", "int", "float"):
        if kinds.get(name, 0):
            return {"bool": "boolean", "int": "integer", "float": "float"}[name]
    return "unknown"


def _verify_archive(root: Path, archive_path: Path | None) -> dict | None:
    if archive_path is None:
        return None
    archive_path = Path(archive_path)
    info = {
        "path": archive_path.name,
        "size_bytes": archive_path.stat().st_size,
        "sha256": _sha256(archive_path),
        "format": "zip",
    }
    with zipfile.ZipFile(archive_path) as archive:
        members = [member for member in archive.infolist() if not member.is_dir()]
        names = [member.filename for member in members]
        for name in names:
            member_path = Path(name.replace("\\", "/"))
            if member_path.is_absolute() or ".." in member_path.parts:
                raise ValueError(f"Unsafe archive path: {name}")
        bad_member = archive.testzip()
        extracted = {
            f"{root.name}/{path.relative_to(root).as_posix()}": path
            for path in dataset_files(root)
        }
        archive_files = {name for name in names}
        size_matches = all(
            name in extracted and extracted[name].stat().st_size == member.file_size
            for name, member in ((item.filename, item) for item in members)
        )
        def same_content(member):
            with archive.open(member) as stream:
                return hashlib.file_digest(stream, "sha256").hexdigest() == _sha256(
                    extracted[member.filename]
                )

        info.update({
            "member_count": len(members),
            "compressed_bytes": sum(member.compress_size for member in members),
            "uncompressed_bytes": sum(member.file_size for member in members),
            "bad_member": bad_member,
            "crc_check": "pass" if bad_member is None else "fail",
            "extracted_member_names_match": archive_files == set(extracted),
            "extracted_sizes_match": size_matches,
            "extracted_sha256_match": (
                bad_member is None and len(names) == len(archive_files)
                and archive_files == set(extracted) and size_matches
                and all(same_content(member) for member in members)
            ),
        })
    return info


def build_pickle_inventory(
    root: Path,
    *,
    source: str | None = None,
    version: str | None = None,
    archive_path: Path | None = None,
    label_axis: int | None = None,
    max_bytes: int = 256 * 1024 * 1024,
    max_elements: int = 20_000_000,
) -> dict:
    """Hash all files and inspect only the restricted numeric pickle grammar."""
    started = perf_counter()
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"Dataset directory does not exist or is not a directory: {root}")
    files = []
    checksums: dict[str, list[str]] = defaultdict(list)
    schema_groups: dict[tuple, list[str]] = defaultdict(list)
    groups: dict[str, dict] = {}
    for path in dataset_files(root):
        relative = path.relative_to(root).as_posix()
        entry = {
            "path": relative,
            "name": path.name,
            "directory": path.relative_to(root).parent.as_posix(),
            "format": path.suffix.lower().lstrip(".") or "unknown",
            "errors": [],
            "object_type": None,
            "rows": None,
            "columns": None,
            "feature_count": None,
            "label_column": None,
            "memory_usage": None,
        }
        try:
            entry["size_bytes"] = path.stat().st_size
            entry["sha256"] = _sha256(path)
            checksums[entry["sha256"]].append(relative)
            if path.suffix.lower() == ".pkl":
                decoded = read_numeric_pickle(
                    path, max_bytes=max_bytes, max_elements=max_elements
                )
                details = _shape_details(decoded.shape)
                if label_axis is not None:
                    if not 0 <= label_axis < details["column_count"]:
                        raise ValueError(f"Label axis {label_axis} is out of range")
                    details.update(
                        feature_count=details["column_count"] - 1,
                        label_axis=label_axis,
                        label_column=f"axis_{label_axis:02d}",
                    )
                entry.update(
                    rows=details["row_count"],
                    object_type=decoded.metadata["object_type"],
                    observed_dtype=decoded.metadata["dtype"],
                    **details,
                    columns=[
                        {
                            "name": f"axis_{index:02d}",
                            "position": index,
                            "observed_dtype": _column_dtype(kinds),
                            "value_type_counts": kinds,
                        }
                        for index, kinds in enumerate(decoded.column_kinds)
                    ],
                    memory_usage={
                        "numpy_object_pointer_bytes": decoded.metadata["pointer_memory_bytes"],
                        "estimated_scalar_bytes": sum(
                            kinds.get("float", 0) * sys.getsizeof(0.0)
                            + kinds.get("nonfinite_float", 0) * sys.getsizeof(0.0)
                            + kinds.get("int", 0) * sys.getsizeof(0)
                            for kinds in decoded.column_kinds
                        ),
                        "measurement": "estimated from scalar types; allocator overhead excluded",
                    },
                    pickle_metadata=decoded.metadata,
                )
                schema_groups[(decoded.metadata["dtype_descriptor"], len(decoded.shape),
                               decoded.shape[-1])].append(relative)
                group = path.parent.relative_to(root).as_posix()
                summary = groups.setdefault(group, {
                    "directory": group,
                    "block_sequence_length": None,
                    "file_count": 0,
                    "file_size_bytes": 0,
                    "sample_count": 0,
                    "row_count": 0,
                    "column_counts": Counter(),
                    "schema_consistent": True,
                })
                block_match = BLOCK_DIRECTORY.search(group)
                if block_match:
                    summary["block_sequence_length"] = int(block_match.group(1))
                summary["file_count"] += 1
                summary["file_size_bytes"] += entry["size_bytes"]
                summary["sample_count"] += details["sample_count"]
                summary["row_count"] += details["row_count"]
                summary["column_counts"][str(details["column_count"])] += 1
            elif path.suffix.lower() == ".pdf":
                entry["document_role"] = "source documentation"
            else:
                entry["inspection"] = "hashed; format-specific parser not configured"
        except (OSError, ValueError, UnsafePickleError) as error:
            entry["errors"].append(f"{type(error).__name__}: {error}")
        files.append(entry)

    group_list = []
    for group in sorted(groups):
        summary = groups[group]
        summary["column_counts"] = dict(summary["column_counts"])
        summary["schema_consistent"] = len(summary["column_counts"]) <= 1
        group_list.append(summary)
    return {
        "dataset_name": root.name,
        "dataset_source": source,
        "dataset_version": version,
        "file_count": len(files),
        "file_format_counts": dict(Counter(entry["format"] for entry in files)),
        "total_file_size_bytes": sum(entry.get("size_bytes", 0) for entry in files),
        "files": files,
        "groups": group_list,
        "schema_groups": [
            {
                "dtype_descriptor": key[0],
                "ndim": key[1],
                "column_count": key[2],
                "paths": paths,
            }
            for key, paths in sorted(schema_groups.items())
        ],
        "duplicate_files": {
            digest: paths for digest, paths in checksums.items() if len(paths) > 1
        },
        "archive": _verify_archive(root, archive_path),
        "label_identification": {
            "label_column": None if label_axis is None else f"axis_{label_axis:02d}",
            "status": "unverified" if label_axis is None else "caller_configured",
            "reason": "Array metadata does not provide column names",
        },
        "measurement_scope": (
            "The 50, 100 and 200 row groups are listed separately and are not combined."
        ),
        "elapsed_seconds": perf_counter() - started,
    }


def _matrix(decoded):
    try:
        import numpy as np
    except ImportError as error:
        raise RuntimeError(
            "NumPy is required for PKL profiling; install it in the isolated inspection environment."
        ) from error
    values = np.frombuffer(decoded.values, dtype=np.float64)
    return values.reshape((-1, decoded.shape[-1]))


def _number(value: float):
    if math.isnan(value):
        return None
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    return float(value)


def _row_key(row) -> bytes:
    return hashlib.sha256(memoryview(row).cast("B")).digest()


def _axis_key(row) -> bytes:
    return hashlib.sha256(memoryview(row[:-1]).cast("B")).digest()


def _accumulate_hashes(db, file_id: int, group: str, matrix, *, batch_size: int = 20_000):
    exact: Counter[bytes] = Counter()
    prefix: Counter[tuple[bytes, bytes]] = Counter()
    inserted = 0
    for row in matrix:
        exact[_row_key(row)] += 1
        prefix[(_axis_key(row), struct.pack("!d", float(row[-1])))] += 1
        if len(exact) >= batch_size:
            db.executemany(
                """INSERT INTO exact_rows VALUES (?, ?, ?, ?)
                   ON CONFLICT(row_hash, file_id) DO UPDATE SET n=n+excluded.n""",
                ((digest, file_id, group, count) for digest, count in exact.items()),
            )
            db.executemany(
                """INSERT INTO prefix_rows VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(prefix_hash, final_value, file_id)
                   DO UPDATE SET n=n+excluded.n""",
                ((digest, value, file_id, group, count)
                 for (digest, value), count in prefix.items()),
            )
            exact.clear()
            prefix.clear()
        inserted += 1
    if exact:
        db.executemany(
            """INSERT INTO exact_rows VALUES (?, ?, ?, ?)
               ON CONFLICT(row_hash, file_id) DO UPDATE SET n=n+excluded.n""",
            ((digest, file_id, group, count) for digest, count in exact.items()),
        )
        db.executemany(
            """INSERT INTO prefix_rows VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(prefix_hash, final_value, file_id)
               DO UPDATE SET n=n+excluded.n""",
            ((digest, value, file_id, group, count)
             for (digest, value), count in prefix.items()),
        )
    return inserted


def _column_report(values, kind_totals: dict[str, int], axis_index: int) -> dict:
    import numpy as np

    values = np.asarray(values, dtype=np.float64)
    present = values[~np.isnan(values)]
    unique, counts = np.unique(present, return_counts=True)
    unique_count = int(unique.size)
    mode_count = int(counts.max()) if counts.size else 0
    present_count = int(present.size)
    missing = int(values.size - present_count)
    infinite = int(np.isinf(values).sum())
    finite = values[np.isfinite(values)]
    high_cardinality = unique_count >= 50 and unique_count / max(present_count, 1) >= 0.95
    observed_dtype = _column_dtype(kind_totals)
    class_candidate = (
        2 <= unique_count <= 50
        and bool(kind_totals.get("int"))
        and not kind_totals.get("float")
        and not kind_totals.get("bool")
    )
    class_frequency = (
        {str(int(value)): int(count) for value, count in zip(unique, counts)}
        if class_candidate else None
    )
    return {
        "name": f"axis_{axis_index:02d}",
        "position": axis_index,
        "observed_dtype": observed_dtype,
        "value_type_counts": kind_totals,
        "missing_count": missing,
        "missing_percent": 100 * missing / values.size if values.size else None,
        "unique_value_count": unique_count,
        "constant": unique_count == 1,
        "near_constant": unique_count > 1 and mode_count / max(present_count, 1) >= 0.99,
        "numeric_conversion_failures": 0,
        "infinite_value_count": infinite,
        "min": _number(float(np.min(finite))) if finite.size else None,
        "max": _number(float(np.max(finite))) if finite.size else None,
        "mean": _number(float(np.mean(finite, dtype=np.float64))) if finite.size else None,
        "median": _number(float(np.median(finite))) if finite.size else None,
        "standard_deviation": _number(float(np.std(finite, ddof=1))) if finite.size > 1 else (
            0.0 if finite.size == 1 else None
        ),
        "high_cardinality": high_cardinality,
        "identifier_candidate": high_cardinality,
        "identifier_candidate_reason": (
            "unnamed positional axis with high cardinality; semantic review is required"
            if high_cardinality else None
        ),
        "label_candidate": class_candidate,
        "candidate_class_frequency": class_frequency,
        "class_imbalance_ratio": (
            max(class_frequency.values()) / min(class_frequency.values())
            if class_frequency else None
        ),
    }


def build_pickle_profile(
    root: Path,
    *,
    source: str | None = None,
    version: str | None = None,
    scratch_dir: Path | None = None,
    label_axis: int | None = None,
    max_bytes: int = 256 * 1024 * 1024,
    max_elements: int = 20_000_000,
) -> dict:
    """Profile each block-size directory independently; never merge the groups."""
    started = perf_counter()
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"Dataset directory does not exist or is not a directory: {root}")
    paths = [path for path in dataset_files(root) if path.suffix.lower() == ".pkl"]
    if not paths:
        raise ValueError(f"No PKL files found in the dataset directory: {root}")

    groups: dict[str, list[Path]] = defaultdict(list)
    for path in paths:
        groups[path.parent.relative_to(root).as_posix()].append(path)
    reports = []
    file_reports = {}
    next_file_id = 0
    group_reports = []

    with TemporaryDirectory(prefix="pkl-profile-", dir=scratch_dir) as temp:
        db = sqlite3.connect(Path(temp) / "row-fingerprints.sqlite3")
        try:
            db.executescript("""
                CREATE TABLE exact_rows (
                    row_hash BLOB, file_id INTEGER, group_name TEXT, n INTEGER,
                    PRIMARY KEY(row_hash, file_id)
                ) WITHOUT ROWID;
                CREATE INDEX exact_file_idx ON exact_rows(file_id);
                CREATE TABLE prefix_rows (
                    prefix_hash BLOB, final_value BLOB, file_id INTEGER,
                    group_name TEXT, n INTEGER,
                    PRIMARY KEY(prefix_hash, final_value, file_id)
                ) WITHOUT ROWID;
            """)
            for group_name in sorted(groups):
                group_paths = sorted(groups[group_name])
                group_parts = []
                group_kind_totals: list[Counter] | None = None
                sequence_length = None
                sample_count = row_count = 0
                group_files = []
                for path in group_paths:
                    decoded = read_numeric_pickle(
                        path, max_bytes=max_bytes, max_elements=max_elements
                    )
                    matrix = _matrix(decoded)
                    details = _shape_details(decoded.shape)
                    if group_kind_totals is None:
                        group_kind_totals = [Counter() for _ in range(details["column_count"])]
                        sequence_length = details["sequence_length"]
                    if len(decoded.column_kinds) != len(group_kind_totals):
                        raise ValueError(f"Schema inconsistency in {path.relative_to(root)}")
                    for index, kinds in enumerate(decoded.column_kinds):
                        group_kind_totals[index].update(kinds)
                    if sequence_length != details["sequence_length"]:
                        raise ValueError(f"Sequence length inconsistency in {group_name}")
                    sample_count += details["sample_count"]
                    row_count += details["row_count"]
                    file_id = next_file_id
                    next_file_id += 1
                    _accumulate_hashes(db, file_id, group_name, matrix)
                    import numpy as np

                    part = Path(temp) / f"part-{file_id}.npy"
                    np.save(part, matrix, allow_pickle=False)
                    group_parts.append((part, matrix.shape[0]))
                    entry = {
                        "path": path.relative_to(root).as_posix(),
                        "group": group_name,
                        "sample_count": details["sample_count"],
                        "row_count": details["row_count"],
                        "columns": details["column_count"],
                        "shape": list(decoded.shape),
                        "object_type": decoded.metadata["object_type"],
                        "duplicate_rows_within_file": None,
                        "rows_shared_with_other_files_in_group": None,
                        "rows_shared_with_other_groups": None,
                        "hash_algorithm": "SHA-256 over each canonical little-endian float64 row",
                    }
                    file_reports[file_id] = entry
                    group_files.append(file_id)
                    reports.append(entry)
                    del matrix, decoded

                if not group_parts or group_kind_totals is None:
                    continue
                import numpy as np

                column_reports = []
                for axis in range(len(group_kind_totals)):
                    column_values = np.empty(row_count, dtype=np.float64)
                    offset = 0
                    for part, length in group_parts:
                        column_values[offset:offset + length] = np.load(
                            part, mmap_mode="r", allow_pickle=False
                        )[:, axis]
                        offset += length
                    column_reports.append(
                        _column_report(column_values, dict(group_kind_totals[axis]), axis)
                    )
                    del column_values

                sequence_constant_axes = []
                candidate_axes = [
                    col["position"] for col in column_reports if col["label_candidate"]
                ]
                if label_axis is not None:
                    if not 0 <= label_axis < len(column_reports):
                        raise ValueError(f"Label axis {label_axis} is out of range")
                    if label_axis not in candidate_axes:
                        candidate_axes.append(label_axis)
                for axis in candidate_axes:
                    constant = True
                    frequency: Counter[str] = Counter()
                    row_frequency: Counter[str] = Counter()
                    for part, _ in group_parts:
                        matrix = np.load(part, allow_pickle=False)
                        # The flattened rows retain sequence order; reshape by the
                        # documented block length before checking label stability.
                        block_size = sequence_length or 1
                        if matrix.shape[0] % block_size:
                            constant = False
                            continue
                        cube = matrix.reshape((-1, block_size, matrix.shape[-1]))
                        labels = cube[:, :, axis]
                        if not np.all((labels == labels[:, :1]) |
                                      (np.isnan(labels) & np.isnan(labels[:, :1]))):
                            constant = False
                        report = column_reports[axis]
                        for values, histogram in ((labels[:, 0], frequency), (labels, row_frequency)):
                            for value, count in zip(*np.unique(values[np.isfinite(values)], return_counts=True)):
                                key = str(int(value)) if report["observed_dtype"] == "integer" else str(float(value))
                                histogram[key] += int(count)
                        del values, labels, cube, matrix
                    if constant:
                        sequence_constant_axes.append({
                            "axis": axis,
                            "sequence_constant": True,
                            "class_count": len(frequency),
                            "class_frequency_by_sequence": dict(sorted(frequency.items())),
                            "class_frequency_by_row": dict(sorted(row_frequency.items())),
                            "class_imbalance_ratio": (
                                max(frequency.values()) / min(frequency.values())
                                if frequency else None
                            ),
                            "label_name": None,
                            "verification": "candidate only; INFO.pdf does not name an axis",
                        })

                label_report = None
                if label_axis is not None:
                    label_report = next(
                        (item for item in sequence_constant_axes if item["axis"] == label_axis),
                        None,
                    )
                    if label_report is None:
                        raise ValueError(f"Label axis {label_axis} varies within blocks in {group_name}")
                    label_report = dict(label_report)
                    counts = label_report["class_frequency_by_sequence"]
                    label_report.update(
                        label_name=f"axis_{label_axis:02d}",
                        verification="caller_configured; checked for consistency within each sequence",
                        missing_rows=column_reports[label_axis]["missing_count"],
                        infinite_rows=column_reports[label_axis]["infinite_value_count"],
                        class_percent_by_sequence={
                            key: 100 * count / sample_count for key, count in counts.items()
                        },
                        majority_classes=[key for key in counts if counts[key] == max(counts.values())],
                        minority_classes=[key for key in counts if counts[key] == min(counts.values())],
                    )

                total_group_samples = sample_count
                for file_id in group_files:
                    file_reports[file_id]["duplicate_rows_within_file"] = db.execute(
                        "SELECT COALESCE(SUM(n-1), 0) FROM exact_rows WHERE file_id=?",
                        (file_id,),
                    ).fetchone()[0]

                reports_by_group = {
                    "directory": group_name,
                    "block_sequence_length": sequence_length,
                    "file_count": len(group_paths),
                    "sample_count": total_group_samples,
                    "row_count": row_count,
                    "column_count": len(group_kind_totals),
                    "feature_count": None if label_axis is None else len(group_kind_totals) - 1,
                    "label": label_report,
                    "schema_consistent": True,
                    "columns": column_reports,
                    "label_candidates": sequence_constant_axes,
                    "memory_usage_bytes": row_count * len(group_kind_totals) * np.dtype(np.float64).itemsize,
                }
                reports_by_group["missing_values"] = sum(
                    col["missing_count"] for col in column_reports
                )
                reports_by_group["infinite_values"] = sum(
                    col["infinite_value_count"] for col in column_reports
                )
                reports_by_group["near_constant_columns"] = [
                    col["name"] for col in column_reports if col["near_constant"]
                ]
                reports_by_group["high_cardinality_columns"] = [
                    col["name"] for col in column_reports if col["high_cardinality"]
                ]
                reports_by_group["schema_inconsistency"] = None
                reports_by_group["files"] = group_files
                group_reports.append(reports_by_group)
                for part, _ in group_parts:
                    part.unlink()
            db.commit()

            for file_id, entry in file_reports.items():
                entry["rows_shared_with_other_files_in_group"] = db.execute("""
                    SELECT COALESCE(SUM(current.n), 0)
                    FROM exact_rows AS current
                    WHERE current.file_id=? AND EXISTS (
                        SELECT 1 FROM exact_rows AS other
                        WHERE other.row_hash=current.row_hash
                          AND other.file_id<>current.file_id
                          AND other.group_name=current.group_name
                    )
                """, (file_id,)).fetchone()[0]
                entry["rows_shared_with_other_groups"] = db.execute("""
                    SELECT COALESCE(SUM(current.n), 0)
                    FROM exact_rows AS current
                    WHERE current.file_id=? AND EXISTS (
                        SELECT 1 FROM exact_rows AS other
                        WHERE other.row_hash=current.row_hash
                          AND other.group_name<>current.group_name
                    )
                """, (file_id,)).fetchone()[0]

            within_group_duplicates = db.execute("""
                SELECT COALESCE(SUM(n-1), 0) FROM exact_rows
            """).fetchone()[0]
            shared_file_rows = db.execute("""
                SELECT COALESCE(SUM(current.n), 0)
                FROM exact_rows AS current
                WHERE EXISTS (
                    SELECT 1 FROM exact_rows AS other
                    WHERE other.row_hash=current.row_hash
                      AND other.file_id<>current.file_id
                      AND other.group_name=current.group_name
                )
            """).fetchone()[0]
            cross_group_rows = db.execute("""
                SELECT COALESCE(SUM(current.n), 0)
                FROM exact_rows AS current
                WHERE EXISTS (
                    SELECT 1 FROM exact_rows AS other
                    WHERE other.row_hash=current.row_hash
                      AND other.group_name<>current.group_name
                )
            """).fetchone()[0]
            group_overlaps = []
            for left, right in combinations(sorted(groups), 2):
                left_count, right_count, shared = db.execute("""
                    WITH counts AS (
                        SELECT row_hash,
                            SUM(CASE WHEN group_name=? THEN n ELSE 0 END) AS left_n,
                            SUM(CASE WHEN group_name=? THEN n ELSE 0 END) AS right_n
                        FROM exact_rows WHERE group_name IN (?, ?) GROUP BY row_hash
                    )
                    SELECT SUM(left_n), SUM(right_n), SUM(MIN(left_n, right_n))
                    FROM counts
                """, (left, right, left, right)).fetchone()
                group_overlaps.append({
                    "groups": [left, right],
                    "row_counts": [left_count, right_count],
                    "matched_row_occurrences": shared,
                })
            near_candidate_rows = db.execute("""
                SELECT COALESCE(SUM(current.n), 0)
                FROM prefix_rows AS current
                WHERE EXISTS (
                    SELECT 1 FROM prefix_rows AS other
                    WHERE other.prefix_hash=current.prefix_hash
                      AND other.final_value<>current.final_value
                )
            """).fetchone()[0]
            near_candidate_distinct_prefixes = db.execute("""
                SELECT COUNT(DISTINCT prefix_hash) FROM prefix_rows AS current
                WHERE EXISTS (
                    SELECT 1 FROM prefix_rows AS other
                    WHERE other.prefix_hash=current.prefix_hash
                      AND other.final_value<>current.final_value
                )
            """).fetchone()[0]
            for group in group_reports:
                group["duplicate_rows_within_files"] = sum(
                    file_reports[file_id]["duplicate_rows_within_file"]
                    for file_id in group["files"]
                )
                group["rows_shared_with_other_files"] = sum(
                    file_reports[file_id]["rows_shared_with_other_files_in_group"]
                    for file_id in group["files"]
                )
                group["rows_shared_with_other_groups"] = sum(
                    file_reports[file_id]["rows_shared_with_other_groups"]
                    for file_id in group["files"]
                )
                del group["files"]
        finally:
            db.close()

    groups_out = sorted(group_reports, key=lambda group: group["directory"])
    return {
        "dataset_name": root.name,
        "dataset_source": source,
        "dataset_version": version,
        "file_count": len(paths),
        "groups": groups_out,
        "summary": {
            "sample_count_by_group": {
                group["directory"]: group["sample_count"] for group in groups_out
            },
            "row_count_by_group": {
                group["directory"]: group["row_count"] for group in groups_out
            },
            "groups_combined": False,
            "total_samples_across_groups": None,
            "reason_total_not_combined": (
                "The 50, 100 and 200 row directories are alternative sequence lengths."
            ),
            "missing_values_by_group": {
                group["directory"]: group["missing_values"] for group in groups_out
            },
            "duplicate_rows_within_files": within_group_duplicates,
            "rows_shared_between_files_in_group": shared_file_rows,
            "rows_shared_between_block_groups": cross_group_rows,
            "exact_multiset_overlap_by_group_pair": group_overlaps,
            "near_duplicate_candidates": {
                "definition": (
                    "Rows with identical values before the final axis and a different "
                    "final value. A positional comparison, not a distance threshold."
                ),
                "row_occurrences": near_candidate_rows,
                "distinct_prefixes": near_candidate_distinct_prefixes,
            },
            "label_column": None if label_axis is None else f"axis_{label_axis:02d}",
            "label_column_candidate": None,
            "label_verification": "candidate distributions only" if label_axis is None
            else "caller configured the position; sequence consistency checked",
        },
        "files": sorted(reports, key=lambda entry: entry["path"]),
        "elapsed_seconds": perf_counter() - started,
    }
