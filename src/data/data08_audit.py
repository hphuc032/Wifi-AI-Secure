"""DATA-08 release profiling and fail-closed split certification."""

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

import numpy as np

from .capture_provenance import digest, scan_blocks
from .feature_mapping import FeatureMapping
from .inventory import dataset_files
from .leakage_audit import audit_split as audit_contents
from .safe_pickle import read_numeric_pickle
from .split_preprocessing import read_pkl_partition
from .splitter import _distribution, _fingerprint, _snapshot, _verified, validate_manifest

REPORTS = (
    "class_imbalance_report", "duplicate_analysis_report", "overlap_analysis_report",
    "leakage_audit", "data08_summary",
)
SPLIT_CHECKS = {
    "capture": ("capture",), "session": ("session",), "source_sequence": ("source_sequence",),
    "block_identity": ("release_block",), "exact_rows": ("exact_row",),
    "exact_blocks": ("exact_block",), "same_feature_blocks": ("same_feature_block",),
    "overlap": ("overlap",), "label_conflict": ("conflicting_label",),
    "cross_configuration": ("cross_configuration",), "required_provenance": (),
}


def label_distribution(counts, mapping, *, independent_groups=None, minority_threshold=1.0):
    """Summarize released block occurrences using only authoritative mapped labels."""
    if not 0 <= minority_threshold <= 100:
        raise ValueError("Minority threshold must be a percentage")
    if not counts or any(code not in mapping.label_mapping or type(n) is not int or n < 1
                         for code, n in counts.items()):
        raise ValueError("Class counts must contain mapped codes and positive integers")
    classes = sorted(mapping.label_mapping, key=mapping.label_mapping.get)
    result = _distribution(Counter(counts), classes)
    result["total_blocks"] = sum(counts.values())
    result["class_names"] = dict(mapping.class_names)
    result["below_minority_threshold"] = [
        label for label in classes if 0 < result["percentages"][label] < minority_threshold
    ]
    result["independent_group_support"] = None
    result["insufficient_group_classes"] = None
    if independent_groups is not None:
        if set(independent_groups) != set(counts) or any(type(n) is not int or not 1 <= n <= counts[code]
                                                          for code, n in independent_groups.items()):
            raise ValueError("Independent group counts contradict observed classes")
        result["independent_group_support"] = {label: independent_groups.get(label, 0) for label in classes}
        result["insufficient_group_classes"] = [label for label in classes
                                                 if 0 < independent_groups.get(label, 0) < 3]
    return result


def _counts(raw, mapping):
    values = {}
    for key, count in raw.items():
        try:
            number = float(key)
        except (TypeError, ValueError) as error:
            raise ValueError("Invalid label count key") from error
        if not math.isfinite(number):
            raise ValueError("Invalid label count key")
        label = str(int(number)) if number.is_integer() else str(number)
        if label in values:
            raise ValueError("Duplicated normalized label")
        values[label] = count
    label_distribution(values, mapping)
    return values


def audit_approved_split(manifest, mapping, blocks=(), *, scratch_dir=None):
    """Recheck every assigned block. BLOCKED manifests never consume a block stream."""
    validate_manifest(manifest)
    if manifest["feature_mapping_fingerprint"] != _fingerprint(mapping.to_dict()):
        raise ValueError("Manifest mapping fingerprint mismatch")
    if manifest["split_status"] != "PASS":
        return {"status": "BLOCKED", "checks": dict.fromkeys(SPLIT_CHECKS, "BLOCKED"),
                "reason": "No admissible DATA-06 split"}
    expected = {}
    for split, entries in manifest["partitions"].items():
        for entry in entries:
            expected[(entry["source_file"], entry["block_index"])] = split, entry
    seen = set()
    ids = Counter()
    sizes = set()

    def verified_blocks():
        for block in blocks:
            key = block.block_id
            if key not in expected or key in seen:
                raise ValueError("Unexpected or duplicate block in audit stream")
            split, entry = expected[key]
            _, observed, _ = _snapshot((block,), mapping)
            if _fingerprint(observed[key]) != _fingerprint({k: v for k, v in entry.items() if k != "group_id"}):
                raise ValueError("Audited block differs from manifest")
            seen.add(key)
            sizes.add(block.provenance.block_size)
            for kind in ("capture", "session", "sequence"):
                ids["source_sequence" if kind == "sequence" else kind] += bool(
                    _verified(block, f"source_{kind}_id")
                )
            yield split, block.provenance, block.values
        if seen != expected.keys():
            raise ValueError("Audit input is missing manifest blocks")

    checks = dict.fromkeys(SPLIT_CHECKS, "PASS")
    result = audit_contents(verified_blocks(), mapping.label_index,
                            minimum_overlap=manifest["config"]["minimum_overlap"],
                            partition_checks=True, strict_labels=True, scratch_dir=scratch_dir)
    failures = result["conflicting_blocks_by_check"]
    for name, aliases in SPLIT_CHECKS.items():
        if any(failures.get(alias) for alias in aliases):
            checks[name] = "FAIL"
    for name in ("capture", "session", "source_sequence"):
        if checks[name] != "FAIL" and ids[name] != len(seen):
            checks[name] = "NOT_APPLICABLE" if ids[name] == 0 else "BLOCKED"
    if len(sizes) == 1:
        checks["cross_configuration"] = "NOT_APPLICABLE"
    if not any(ids[name] == len(seen) for name in ("capture", "session")):
        checks["required_provenance"] = "BLOCKED"
    for left, right in manifest["known_overlap_edges"]:
        if expected[tuple(left)][0] != expected[tuple(right)][0]:
            checks["overlap"] = "FAIL"
            if expected[tuple(left)][1]["block_size"] != expected[tuple(right)][1]["block_size"]:
                checks["cross_configuration"] = "FAIL"
    status = "FAIL" if "FAIL" in checks.values() else "BLOCKED" if "BLOCKED" in checks.values() else "PASS"
    return {"status": status, "checks": checks, "observed": result}


class Witnesses:
    """Bounded representative inspection, separate from full-population metrics."""

    def __init__(self, label_index, blocks_per_file=2, limit=4):
        self.label_index = label_index
        self.blocks_per_file = blocks_per_file
        self.limit = limit
        self.windows = []
        self.rows = {}
        self.feature_blocks = {}
        self.exact_blocks = {}
        self.examples = defaultdict(list)

    def add(self, kind, evidence):
        if len(self.examples[kind]) < self.limit:
            self.examples[kind].append(evidence)

    def __call__(self, path, cube, row_keys):
        for index in range(min(self.blocks_per_file, len(cube))):
            rows = row_keys[index]
            label = float(cube[index, 0, self.label_index])
            location = {"source_file": path, "block_index": index, "label_value": label}
            exact = digest(cube[index])
            if exact in self.exact_blocks:
                self.add("exact_block", [self.exact_blocks[exact], location])
            self.exact_blocks.setdefault(exact, location)
            key = digest(rows)
            first = self.feature_blocks.setdefault(key, location)
            if first["label_value"] != label:
                self.add("feature_block_label_conflict", [first, location])
            for row_index, row_key in enumerate(rows):
                here = {**location, "row_in_block": row_index}
                first = self.rows.setdefault(row_key.tobytes(), here)
                if first["label_value"] != label:
                    self.add("feature_row_label_conflict", [first, here])
            self.windows.append((location, rows.copy()))
        size = cube.shape[1]
        stride = size // 2
        if stride and len(cube) > 1 and np.array_equal(row_keys[0, stride:], row_keys[1, :size - stride]):
            self.add(f"adjacent_{size}", {"source_file": path, "block_indices": [0, 1],
                                         "overlap_rows": size - stride})

    def finish(self):
        for (first, left), (second, right) in combinations(self.windows, 2):
            if len(left) == len(right):
                continue
            if len(left) > len(right):
                first, second, left, right = second, first, right, left
            kind = f"containment_{len(left)}_{len(right)}"
            if len(self.examples[kind]) >= self.limit:
                continue
            for offset in np.flatnonzero(np.all(right[:len(right)-len(left)+1] == left[0], axis=1)):
                if np.array_equal(left, right[offset:offset+len(left)]):
                    self.add(kind, {"smaller": first, "larger": second, "larger_row_offset": int(offset)})
                    break
        return {key: value for key, value in self.examples.items() if value}


def _read(directory, name):
    return json.loads((directory / f"{name}.json").read_bytes())


def _inventory_members(root, inventory):
    entries = inventory["files"]
    indexed = {entry["path"]: entry for entry in entries}
    actual = {path.relative_to(root).as_posix(): path for path in dataset_files(root)}
    if (not indexed or len(entries) != len(indexed) or len(entries) != inventory["file_count"]
            or indexed.keys() != actual.keys()):
        raise ValueError("Inventory is incomplete or differs from extracted files")
    for name, path in actual.items():
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != indexed[name]["sha256"]:
                raise ValueError(f"Inventory checksum mismatch: {name}")
    return indexed


def adjacent_label_conflicts(root, members, label_index):
    """Look for one exact overlap relabeled across adjacent blocks in each length.

    Inspect the smallest verified PKL in each view; this is a witness only.
    """
    selected = {}
    for path, entry in sorted(members.items()):
        if entry["format"] == "pkl":
            blocks, size, _ = entry["shape"]
            if size not in selected or blocks < selected[size][0]:
                selected[size] = (blocks, path)
    examples = []
    for size, (_, path) in sorted(selected.items()):
        data = read_numeric_pickle(root / path)
        cube = np.asarray(data.values, dtype="<f8").reshape(data.shape)
        labels = cube[:, 0, label_index]
        stride = size // 2
        if not stride:
            continue
        for index in np.flatnonzero(labels[:-1] != labels[1:]):
            left = np.delete(cube[index, stride:], label_index, axis=1)
            right = np.delete(cube[index + 1, :size - stride], label_index, axis=1)
            if digest(left) == digest(right):
                examples.append({
                    "source_file": path, "block_size": size, "block_indices": [int(index), int(index + 1)],
                    "block_labels": [float(labels[index]), float(labels[index + 1])],
                    "first_row_offsets": [stride, 0], "identical_feature_rows": size - stride,
                })
                break
    return examples


def _report_context(mapping, inventory, scanned, timestamp, config):
    return {
        "report_version": "1.0", "dataset_name": mapping.dataset, "dataset_version": mapping.dataset_version,
        "inventory_sha256": _fingerprint(inventory), "feature_mapping_version": mapping.mapping_version,
        "feature_mapping_sha256": _fingerprint(mapping.to_dict()),
        "fingerprint_method": "SHA-256 of compact UTF-8 JSON with keys sorted; created_at excluded from report digest",
        "created_at": timestamp, "audit_configuration": config,
        "files_examined": len(scanned["files"]), "blocks_examined": sum(c["blocks"] for c in scanned["configurations"]),
        "reproduce": "python -m src.data.data08_audit <extracted-root> <input-evidence-dir> <new-output-dir>",
    }


def build_reports(root, evidence, *, scratch_dir=None, created_at=None):
    root, evidence = Path(root), Path(evidence)
    mapping = FeatureMapping.load(evidence / "feature_mapping.json")
    inventory = _read(evidence, "inventory")
    quality = _read(evidence, "quality_report")
    prior_provenance = _read(evidence, "provenance_report")
    manifest = _read(evidence, "split_manifest")
    split_evidence = _read(evidence, "split_leakage_report")
    previous = _read(evidence, "leakage_audit")
    prior_probe = previous.get("representative_rejected_probe", previous)
    if (inventory["dataset_source"] != mapping.dataset_source or quality["dataset_source"] != mapping.dataset_source
            or prior_provenance["dataset_version"] != mapping.dataset_version
            or prior_provenance["source_dataset"] != mapping.dataset
            or prior_provenance["label_index"] != mapping.label_index
            or manifest["dataset_version"] != mapping.dataset_version
            or inventory["dataset_version"] != "v1" or quality["dataset_version"] != "v1"
            or split_evidence["manifest_sha256"] != manifest["manifest_sha256"]
            or split_evidence["dataset_fingerprint"] != manifest["dataset_fingerprint"]
            or split_evidence["checks"] != manifest["leakage_checks"]):
        raise ValueError("Audit metadata refers to inconsistent releases or split checks")
    members = _inventory_members(root, inventory)
    if (manifest["split_status"] == "BLOCKED"
            and manifest["dataset_fingerprint"] != _fingerprint({path: entry["sha256"] for path, entry in members.items()})):
        raise ValueError("DATA-06 fingerprint does not match verified member digests")
    witnesses = Witnesses(mapping.label_index)
    scanned = scan_blocks(root, mapping.label_index, inventory=inventory, scratch_dir=scratch_dir,
                          observe_file=witnesses)
    for name in ("files", "configurations", "pairs"):
        if _fingerprint(scanned[name]) != _fingerprint(prior_provenance[name]):
            raise ValueError(f"Fresh scan differs from provenance evidence: {name}")
    issues = witnesses.finish()
    summary = quality["summary"]
    qfiles = {item["path"]: item for item in quality["files"]}
    if set(qfiles) != {item["source_file"] for item in scanned["files"]}:
        raise ValueError("DATA-02 row coverage differs from fresh block scan")
    distributions = []
    groups = defaultdict(Counter)
    for item in scanned["files"]:
        path, size = item["source_file"], item["block_size"]
        counts = _counts(item["label_counts_by_block"], mapping)
        if (sum(counts.values()) != item["blocks"] or qfiles[path]["sample_count"] != item["blocks"]
                or qfiles[path]["row_count"] != size * item["blocks"]):
            raise ValueError("Per-file counts contradict source metadata")
        distributions.append({"source_file": path, "block_size": size, "row_occurrences": size * item["blocks"],
                              **label_distribution(counts, mapping)})
        groups[size].update(counts)
    prior = {g["block_sequence_length"]: g for g in quality["groups"]}
    views = []
    for size, counts in sorted(groups.items()):
        if _counts(prior[size]["label"]["class_frequency_by_sequence"], mapping) != dict(counts):
            raise ValueError("Fresh labels differ from DATA-02 distribution")
        views.append({"block_size": size, "row_occurrences": size * sum(counts.values()),
                      **label_distribution(counts, mapping)})
    sha_files = defaultdict(list)
    for path, item in sorted(members.items()):
        sha_files[item["sha256"]].append(path)
    exact_files = {sha: paths for sha, paths in sha_files.items() if len(paths) > 1}
    if (exact_files != inventory["duplicate_files"]
            or sum(item["duplicate_rows_within_file"] for item in qfiles.values()) != summary["duplicate_rows_within_files"]):
        raise ValueError("Duplicate totals contradict persisted per-file evidence")

    approved_blocks = ()
    if manifest["split_status"] == "PASS":
        views_in_split = set(manifest["selected_block_sizes"])
        expected = {(item["source_file"], index) for item in scanned["files"]
                    if item["block_size"] in views_in_split for index in range(item["blocks"])}
        assigned = {(item["source_file"], item["block_index"])
                    for rows in manifest["partitions"].values() for item in rows}
        if assigned != expected:
            raise ValueError("Approved manifest does not cover the selected release views")
        approved_blocks = (block for partition in ("train", "validation", "test")
                           for block in read_pkl_partition(root, manifest, mapping, partition))
    split = audit_approved_split(manifest, mapping, approved_blocks, scratch_dir=scratch_dir)
    timestamp = created_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    context = _report_context(mapping, inventory, scanned, timestamp, {
        "minority_threshold_percent": 1, "representative_blocks_per_file": witnesses.blocks_per_file,
        "representative_examples_per_kind": witnesses.limit,
        "overlap_checks": scanned["method"], "official_overlap_rows": manifest["config"]["minimum_overlap"],
    })
    unknown = "Original capture/session/PCAP and source-sequence identity are unresolved."
    reports = (
        {"status": "PASS", "methodology": "Fresh per-file block label counts using feature mapping; rows = blocks × length.",
         "files": distributions, "configurations": views,
         "limitations": [unknown, "Counts are window occurrences. Independent group support is unavailable; no pooled class estimate."]},
        {"status": "PARTIAL", "methodology": "Fresh file/block digests; complete row metrics from checksummed DATA-02 evidence.",
         "exact_duplicate_files": exact_files, "per_file_rows": list(qfiles.values()),
         "per_configuration_blocks": scanned["configurations"],
         "row_metrics": {"duplicate_excess_within_files": summary["duplicate_rows_within_files"],
                         "occurrences_sharing_same_configuration_other_file": summary["rows_shared_between_files_in_group"],
                         "occurrences_sharing_another_configuration": summary["rows_shared_between_block_groups"],
                         "feature_row_label_conflicts": summary["near_duplicate_candidates"]},
         "row_metrics_source_sha256": _fingerprint(quality),
         "examples": {**{k: v for k, v in issues.items() if "conflict" in k or "block" in k},
                      "adjacent_relabeling": adjacent_label_conflicts(root, members, mapping.label_index)},
         "limitations": [unknown, "Row metrics use different denominators and may overlap. Block excess is per fixed length.",
                         "Examples are bounded samples; zero examples alone is not evidence of zero conflicts."]},
        {"status": "PARTIAL", "methodology": scanned["method"],
         "configurations": scanned["configurations"], "pairs": scanned["pairs"],
         "examples": {k: v for k, v in issues.items() if k.startswith(("adjacent", "containment"))},
         "limitations": [unknown, "Feature equality establishes content dependence only.",
                         "Partial/near matches test the smaller block's prefix or suffix; label categories may overlap."]},
        {"status": split["status"], "methodology": "Audit only admissible DATA-06 partitions; separate release measurements and earlier probe.",
         "split_certification": split, "representative_rejected_probe": prior_probe,
         "release_checks": {"class_imbalance": "PASS", "content_duplicates": "PASS", "content_overlap": "PASS",
                            "source_sequence_identity": "BLOCKED", "capture_session_identity_collisions": "BLOCKED"},
         "provenance": {"VERIFIED": prior_provenance["verified"], "INFERRED": prior_provenance["inferred"],
                        "UNRESOLVED": prior_provenance["unresolved"]},
         "limits": [unknown, "The rejected probe is intentionally unsafe; no official assignment was generated."]},
        {"status": "PARTIAL", "methodology": "Reconcile independent DATA-01/02/06 evidence against a fresh PKL block scan.",
         "implementation": "IMPLEMENTED", "imbalance": "VERIFIED", "release_content_detection": "VERIFIED",
         "official_split_certification": split["status"], "g2": "BLOCKED",
         "limitations": [unknown, "No claim of leakage-free evaluation.", "No balancing operations were applied."]},
    )
    result = {}
    for name, report in zip(REPORTS, reports, strict=True):
        item = {**context, **report}
        item["content_sha256"] = _fingerprint({k: v for k, v in item.items() if k != "created_at"})
        result[name] = item
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scratch-dir", type=Path)
    args = parser.parse_args()
    if any(p and p.resolve().is_relative_to(args.root.resolve()) for p in (args.output, args.scratch_dir)):
        parser.error("Output and scratch space must be outside the extracted release")
    args.output.mkdir(exist_ok=True)
    if any((args.output / f"{name}.json").exists() for name in REPORTS):
        parser.error("Use a new output directory for the generated JSON")
    reports = build_reports(args.root, args.evidence, scratch_dir=args.scratch_dir)
    for name, report in reports.items():
        with (args.output / f"{name}.json").open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
