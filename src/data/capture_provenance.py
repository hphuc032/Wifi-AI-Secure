"""Capture evidence and content matching for safely decoded numeric blocks."""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .inventory import dataset_files
from .provenance import INFERRED, UNRESOLVED
from .safe_pickle import read_numeric_pickle

_BLOCK_PATH = re.compile(r"data_blocks_w_(\d+)_rows/(\d+)_(\d+)_attack\.pkl")


def digest(values):
    """Hash ordered, contiguous bytes. Callers use canonical little-endian arrays."""
    return hashlib.sha256(memoryview(np.ascontiguousarray(values)).cast("B")).digest()


def row_hashes(rows):
    return np.frombuffer(b"".join(map(digest, rows)), dtype="<u8").reshape(-1, 4)


_BASE = 1_000_003


def rolling(tokens, length):
    """Return an unsigned polynomial fingerprint at each contained start offset."""
    count = tokens.shape[1] - length + 1
    result = np.empty((len(tokens), count), dtype=np.uint64)
    first = np.zeros(len(tokens), dtype=np.uint64)
    for offset in range(length):
        first = first * _BASE + tokens[:, offset]
    result[:, 0] = first
    power = pow(_BASE, length - 1, 1 << 64)
    for offset in range(1, count):
        result[:, offset] = (
            (result[:, offset - 1] - tokens[:, offset - 1] * power) * _BASE
            + tokens[:, offset + length - 1]
        )
    return result


def _lookup(smaller_parts, length, *, both_ends=False):
    fingerprints = set()
    keys_by_block = []
    for rows, labels in smaller_parts:
        starts = (0, rows.shape[1] - length) if both_ends else (0,)
        for row, label in zip(rows, labels):
            keys = [digest(row[start:start + length]) for start in starts]
            keys_by_block.append((keys, float(label)))
        for start in starts:
            fingerprints.update(map(int, rolling(rows[:, start:start + length, 0], length)[:, 0]))
    return np.asarray(sorted(fingerprints), dtype=np.uint64), keys_by_block


def _parts(paths):
    for row_path, label_path in paths:
        yield np.load(row_path, mmap_mode="r"), np.load(label_path, mmap_mode="r")


def _matching_labels(larger_paths, length, fingerprints, wanted):
    matches = defaultdict(set)
    if not len(fingerprints):
        return matches
    for rows, labels in _parts(larger_paths):
        for offset in range(0, len(rows), 2048):
            batch = rows[offset:offset + 2048]
            hashes = rolling(batch[:, :, 0], length)
            locations = np.searchsorted(fingerprints, hashes)
            np.minimum(locations, len(fingerprints) - 1, out=locations)
            for i, j in zip(*np.nonzero(fingerprints[locations] == hashes)):
                key = digest(batch[i, j:j + length])
                if key in wanted:
                    matches[key].add(float(labels[offset + i]))
    return matches


def _compare(smaller_paths, larger_paths, size, larger_size):
    measurements = {}
    denominator = None
    full = partial = near = []
    for kind, length in (("full", size), ("partial", max(1, size // 2)),
                         ("near", (size * 9 + 9) // 10)):
        fingerprints, keys = _lookup(_parts(smaller_paths), length, both_ends=kind != "full")
        wanted = {key for block_keys, _ in keys for key in block_keys}
        matches = _matching_labels(larger_paths, length, fingerprints, wanted)
        denominator = len(keys)
        exists = [any(key in matches for key in block_keys) for block_keys, _ in keys]
        if kind == "full":
            full = exists
            measurements.update(
                same_features=sum(full),
                same_features_same_label=sum(label in matches.get(block_keys[0], ())
                                             for block_keys, label in keys),
                same_features_different_label=sum(
                    bool(matches.get(block_keys[0], set()) - {label}) for block_keys, label in keys
                ),
            )
        elif kind == "partial":
            partial = exists
        else:
            near = exists
    measurements["partial_only"] = sum(match and not exact for match, exact in zip(partial, full))
    measurements["near_only"] = sum(match and not exact for match, exact in zip(near, full))
    return {
        "smaller_block_size": size,
        "larger_block_size": larger_size,
        "smaller_block_count": denominator,
        "counts": measurements,
        "percent_of_smaller_blocks": {key: 100 * count / denominator for key, count in measurements.items()},
    }


def scan_blocks(root, label_index, *, inventory=None, scratch_dir=None, observe_file=None):
    """Inspect one source file at a time; stage only row fingerprints on disk."""
    root = Path(root)
    known = {item["path"]: item for item in inventory["files"] if item["format"] == "pkl"} if inventory else {}
    paths = [path for path in dataset_files(root) if path.suffix.lower() == ".pkl"]
    if not paths or (inventory and set(known) != {path.relative_to(root).as_posix() for path in paths}):
        raise ValueError("PKL files are missing or differ from inventory")
    files = []
    parts = defaultdict(list)
    block_keys = defaultdict(Counter)
    feature_keys = defaultdict(Counter)
    width = None
    with TemporaryDirectory(dir=scratch_dir) as temp:
        for index, path in enumerate(paths):
            relative = path.relative_to(root).as_posix()
            if known:
                with path.open("rb") as source:
                    if hashlib.file_digest(source, "sha256").hexdigest() != known[relative]["sha256"]:
                        raise ValueError(f"PKL checksum differs from inventory: {relative}")
            decoded = read_numeric_pickle(path)
            if len(decoded.shape) != 3:
                raise ValueError(f"Expected 3D block array: {relative}")
            count, size, columns = decoded.shape
            if not 0 <= label_index < columns or (width is not None and columns != width):
                raise ValueError(f"PKL column mismatch: {relative}")
            width = columns
            if known and list(decoded.shape) != known[relative]["shape"]:
                raise ValueError(f"PKL shape differs from inventory: {relative}")
            cube = np.asarray(decoded.values, dtype="<f8").reshape(decoded.shape)
            labels = cube[:, :, label_index]
            if not np.all(np.isfinite(labels)) or not np.all(labels == labels[:, :1]):
                raise ValueError(f"Expected one finite label per block: {relative}")
            feature_rows = np.delete(cube, label_index, axis=2)
            hashed = row_hashes(feature_rows.reshape(count * size, columns - 1)).reshape(count, size, 4)
            if observe_file is not None:
                observe_file(relative, cube, hashed)
            file_blocks = Counter(map(digest, cube))
            file_features = Counter(map(digest, hashed))
            block_keys[size].update(file_blocks)
            feature_keys[size].update(file_features)
            row_path = Path(temp) / f"{index}-rows.npy"
            label_path = Path(temp) / f"{index}-labels.npy"
            np.save(row_path, hashed, allow_pickle=False)
            np.save(label_path, labels[:, 0], allow_pickle=False)
            parts[size].append((row_path, label_path))
            stride = size // 2
            scenario = _BLOCK_PATH.fullmatch(relative)
            scenario_id = int(scenario[3]) if scenario and int(scenario[1]) == int(scenario[2]) == size else None
            files.append({
                "source_file": relative,
                "block_size": size,
                "blocks": count,
                "block_index_range": [0, count - 1],
                "scenario_id": scenario_id,
                "scenario_status": INFERRED if scenario_id is not None else UNRESOLVED,
                "capture_provenance_status": UNRESOLVED,
                "column_kinds": decoded.column_kinds,
                "label_counts_by_block": dict(sorted(Counter(map(float, labels[:, 0])).items())),
                "exact_duplicate_excess": count - len(file_blocks),
                "adjacent_pairs": count - 1,
                "half_stride_matches": int(np.all(
                    hashed[:-1, stride:] == hashed[1:, :size - stride], axis=(1, 2)
                ).sum()) if stride else 0,
                "measured_stride": stride if stride else None,
            })
            del cube, labels, feature_rows, hashed, decoded

        pairs = [_compare(parts[a], parts[b], a, b) for a, b in combinations(sorted(parts), 2)]
    groups = []
    for size in sorted(parts):
        selected = [item for item in files if item["block_size"] == size]
        count = sum(item["blocks"] for item in selected)
        adj = sum(item["adjacent_pairs"] for item in selected)
        overlap = sum(item["half_stride_matches"] for item in selected)
        groups.append({
            "block_size": size, "blocks": count, "row_occurrences": count * size,
            "exact_duplicate_excess": count - len(block_keys[size]),
            "repeated_feature_sequence_excess": count - len(feature_keys[size]),
            "adjacent_pairs": adj, "half_stride_matches": overlap,
            "half_stride_percent": 100 * overlap / adj if adj else None,
        })
    return {
        "label_index": label_index,
        "files": files, "configurations": groups, "pairs": pairs,
        "method": {
            "exact_block": "SHA-256 of canonical float64 rows with label in source position",
            "row_fingerprint": "SHA-256 of canonical little-endian float64 feature rows",
            "matching": "All contained starts in larger blocks; rolling filter confirmed by SHA-256 of ordered row fingerprints",
            "partial_only": "Half-length prefix or suffix matches somewhere in a larger block, with no full feature sequence match",
            "near_only": "At least 90% prefix or suffix matches somewhere in a larger block, with no full feature sequence match",
            "label_categories": "Same-label and different-label matches can both occur for one smaller block"
        },
    }


def evidence_report(report):
    """Add evidence scoped to the published Zenodo v1 AWID3 derivative."""
    report.update(
        source_dataset="awid3_feature_fusion", dataset_version="zenodo_v1",
        provenance_status=UNRESOLVED, capture_based_split="BLOCKED",
        verified={
            "source_release": "Zenodo v1, DOI 10.5281/zenodo.17406710",
            "coordinates": "Release relative PKL path, zero-based block ordinal and within-block row ordinal",
            "block_generation": "Paper §3.2 describes chronological sorting, timestamp removal, half-block stride and block-level labels",
        },
        inferred={
            "scenario": {"confidence": "high", "evidence": "INFO.pdf scenario numbering and per-file block counts match release filenames"},
            "alternate_representations": {"confidence": "high", "evidence": "Adjacent half-stride matches and cross-size ordered containment support related source sequences at release level"},
        },
        unresolved={
            "original_csv_pcap": None, "source_capture_id": None, "source_session_id": None,
            "source_timestamp": None, "source_start_row": None, "source_end_row": None,
            "source_sequence_id": None,
            "reason": "Release provides arrays and scenario totals without per-block original-record keys. Feature equality cannot uniquely identify a capture.",
        },
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scratch-dir", type=Path)
    args = parser.parse_args()
    root = args.dataset.resolve()
    if any(path and path.resolve().is_relative_to(root) for path in (args.output, args.scratch_dir)):
        parser.error("Output and scratch space must be outside the input dataset")
    inventory = json.loads(args.inventory.read_bytes())
    if inventory["dataset_version"] != "v1" or not inventory["dataset_source"].endswith("/10.5281/zenodo.17406710"):
        parser.error("Expected the Zenodo v1 inventory")
    axes = {item["label_axis"] for item in inventory["files"] if item["format"] == "pkl"}
    if len(axes) != 1 or None in axes:
        parser.error("Inventory must declare one consistent PKL label position")
    report = evidence_report(scan_blocks(
        args.dataset, axes.pop(), inventory=inventory, scratch_dir=args.scratch_dir
    ))
    with args.output.open("x", encoding="utf-8") as output:
        output.write(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
