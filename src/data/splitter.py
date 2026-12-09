"""Deterministic grouped split planning and manifest validation for numeric blocks."""

import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import numpy as np

from .capture_provenance import digest
from .leakage_audit import audit_split
from .provenance import BlockProvenance, VERIFIED

PARTITIONS = ("train", "validation", "test")
GROUP_FIELDS = {"capture": "source_capture_id", "session": "source_session_id",
                "source_sequence": "source_sequence_id"}
CHECKS = (
    "block_identity", "exact_rows", "exact_sequences", "overlapping_sequences",
    "group_integrity", "conflicting_labels", "cross_configuration", "required_provenance",
    "unknown_lineage",
)


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _fingerprint(value):
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _is_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


@dataclass(frozen=True)
class SplitConfig:
    ratios: tuple[float, float, float] = (0.70, 0.15, 0.15)
    seed: int = 42
    strategy: str = "auto"
    block_sizes: tuple[int, ...] = ()
    minimum_overlap: int = 25

    def __post_init__(self):
        object.__setattr__(self, "ratios", tuple(self.ratios))
        sizes = tuple(self.block_sizes)
        if (len(self.ratios) != 3 or any(type(r) not in (int, float) or not 0 < r < 1
                                       for r in self.ratios)
                or not math.isclose(sum(self.ratios), 1, abs_tol=1e-12, rel_tol=0)):
            raise ValueError("Three positive split ratios must sum to one")
        if type(self.seed) is not int or type(self.minimum_overlap) is not int or self.minimum_overlap < 1:
            raise ValueError("Expected integer seed and positive minimum overlap")
        if self.strategy not in ("auto", *GROUP_FIELDS, "overlap_component"):
            raise ValueError("Unknown grouping strategy")
        if any(type(size) is not int or size < 1 for size in sizes) or len(set(sizes)) != len(sizes):
            raise ValueError("Block sizes must be distinct positive integers")
        object.__setattr__(self, "block_sizes", tuple(sorted(sizes)))


@dataclass(frozen=True)
class SplitBlock:
    provenance: BlockProvenance
    values: np.ndarray
    source_sha256: str | None = None

    @property
    def block_id(self):
        return self.provenance.source_file, self.provenance.block_index


def _verified(block, field):
    p = block.provenance
    value = getattr(p, field)
    return value if p.provenance_status == VERIFIED and p.evidence and isinstance(value, str) and value.strip() else None


def overlap_components(block_ids, edges):
    """Group block IDs connected by measured or otherwise verified overlap edges."""
    parents = {key: key for key in block_ids}

    def root(key):
        while key != parents[key]:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    for left, right in edges:
        if left not in parents or right not in parents:
            raise ValueError("Overlap edge references an unknown block")
        first, second = sorted((root(left), root(right)))
        parents[second] = first
    return {key: root(key) for key in sorted(parents)}


def _label(values, mapping):
    column = values[:, mapping.label_index]
    label = float(column[0])
    if not math.isfinite(label) or not np.all(column == label):
        raise ValueError("Each block requires one finite, consistent label")
    key = str(int(label)) if label.is_integer() else str(label)
    if key not in mapping.label_mapping:
        raise ValueError(f"Unknown block label: {key}")
    return key


def _snapshot(blocks, mapping):
    ordered = sorted(blocks, key=lambda block: block.block_id)
    if not ordered:
        raise ValueError("Dataset view has no blocks")
    entries = {}
    for block in ordered:
        p = block.provenance
        values = np.asarray(block.values, dtype="<f8")
        relative = PurePosixPath(p.source_file)
        if (p.source_dataset != mapping.dataset or p.dataset_version != mapping.dataset_version
                or values.shape != (p.block_size, mapping.feature_count + 1)
                or relative.is_absolute() or ".." in relative.parts or ":" in p.source_file
                or "\\" in p.source_file or relative.as_posix() != p.source_file
                or type(p.block_index) is not int or type(p.block_size) is not int
                or (block.source_sha256 is not None and not _is_digest(block.source_sha256))):
            raise ValueError(f"Invalid block metadata or dimensions: {block.block_id}")
        if block.block_id in entries:
            raise ValueError(f"Duplicate source block ID: {block.block_id}")
        entries[block.block_id] = {
            "source_file": p.source_file, "block_index": p.block_index, "block_size": p.block_size,
            "source_sha256": block.source_sha256, "block_sha256": digest(values).hex(),
            "original_label": _label(values, mapping),
            "provenance": {**asdict(p), "evidence": list(p.evidence)},
        }
    fingerprint = _fingerprint({
        "mapping": mapping.to_dict(), "blocks": list(entries.values()),
    })
    return ordered, entries, fingerprint


def _distribution(counts, classes):
    total = sum(counts.values())
    counts = {label: counts[label] for label in classes}
    observed = [count for count in counts.values() if count]
    return {
        "counts": counts, "percentages": {label: 100 * count / total if total else 0
                                          for label, count in counts.items()},
        "missing_classes": [label for label, count in counts.items() if not count],
        "majority_classes": [label for label, count in counts.items() if observed and count == max(observed)],
        "minority_classes": [label for label, count in counts.items() if observed and count == min(observed)],
        "imbalance_ratio": max(observed) / min(observed) if observed else None,
    }


def _assign(groups, entries, ratios, seed):
    """Greedily minimize normalized size and per-class target deficits."""
    rng = random.Random(seed)
    histograms = {group: Counter(entries[key]["original_label"] for key in groups[group])
                  for group in sorted(groups)}
    total = sum(histograms.values(), Counter())
    size = sum(total.values())
    jitter = {group: rng.random() for group in histograms}
    order = sorted(histograms, key=lambda group: (
        min(total[label] for label in histograms[group]), -len(groups[group]), jitter[group]
    ))
    counts = {split: Counter() for split in PARTITIONS}
    result = {split: [] for split in PARTITIONS}
    for index, group in enumerate(order):
        empty = [split for split in PARTITIONS if not result[split]]
        choices = empty if len(order) - index == len(empty) else PARTITIONS

        def cost(split):
            ratio = ratios[PARTITIONS.index(split)]
            current = counts[split]
            added = histograms[group]
            metrics = [(sum(current.values()), len(groups[group]), size)]
            metrics.extend((current[label], count, total[label]) for label, count in added.items())
            return sum(((before + change) / overall - ratio) ** 2 - (before / overall - ratio) ** 2
                       for before, change, overall in metrics)

        chosen = min(choices, key=cost)
        result[chosen].extend(groups[group])
        counts[chosen].update(histograms[group])
    return {split: sorted(keys) for split, keys in result.items()}


def _content_checks(ordered, destinations, entries, mapping, config, groups, edges, scratch_dir):
    audit = audit_split(((destinations[block.block_id], block.provenance, block.values) for block in ordered),
                        mapping.label_index, minimum_overlap=config.minimum_overlap,
                        scratch_dir=scratch_dir, partition_checks=True)
    failures = audit["conflicting_blocks_by_check"]
    checks = {name: "PASS" for name in CHECKS}
    for name, aliases in {
        "block_identity": ("release_block",), "exact_rows": ("exact_row",),
        "exact_sequences": ("exact_block", "same_feature_block"), "overlapping_sequences": ("overlap",),
        "group_integrity": ("capture", "session", "source_sequence"),
        "conflicting_labels": ("conflicting_label",), "cross_configuration": ("cross_configuration",),
    }.items():
        if any(failures.get(alias) for alias in aliases):
            checks[name] = "FAIL"
    if any(len({destinations[key] for key in members}) > 1 for members in groups.values()):
        checks["group_integrity"] = "FAIL"
    edge_crossings = sum(destinations[left] != destinations[right] for left, right in edges)
    if edge_crossings:
        checks["overlapping_sequences"] = "FAIL"
        if any(destinations[left] != destinations[right] and entries[left]["block_size"] != entries[right]["block_size"]
               for left, right in edges):
            checks["cross_configuration"] = "FAIL"
    audit["known_edge_crossings"] = edge_crossings
    if len({block.provenance.block_size for block in ordered}) == 1:
        checks["cross_configuration"] = "NOT_APPLICABLE"
    return checks, audit


class DatasetSplitter:
    """Build manifests from verified lineage, with component proposals kept exploratory."""

    def __init__(self, mapping, config=SplitConfig()):
        self.mapping = mapping
        self.config = config

    def _view(self, blocks):
        if self.config.block_sizes:
            selected = [block for block in blocks if block.provenance.block_size in self.config.block_sizes]
            if {block.provenance.block_size for block in selected} != set(self.config.block_sizes):
                raise ValueError("Dataset is missing a selected block size")
            return selected
        blocks = list(blocks)
        if len({block.provenance.block_size for block in blocks}) > 1:
            raise ValueError("Select block_sizes explicitly for multiple configurations")
        return blocks

    def _groups(self, blocks, edges):
        strategy = self.config.strategy
        identities = {name: {block.block_id: _verified(block, field) for block in blocks}
                      for name, field in GROUP_FIELDS.items()}
        complete = [name for name, by_block in identities.items() if all(by_block.values())]
        if strategy == "auto":
            strategy = next(iter(complete), None)
        if strategy != "overlap_component" and strategy not in complete:
            return None, {}
        if strategy == "overlap_component" and {key for edge in edges for key in edge} != {
            block.block_id for block in blocks
        }:
            return None, {}
        related = list(edges)
        for by_block in identities.values():
            first = {}
            for key, identity in by_block.items():
                if identity is not None:
                    related.append((key, first.setdefault(identity, key)))
        components = overlap_components((block.block_id for block in blocks), related)
        groups = defaultdict(list)
        for key, root in components.items():
            groups[_json(root)].append(key)
        return strategy, groups

    def _plan(self, blocks, known_overlaps, scratch_dir):
        ordered, entries, fingerprint = _snapshot(self._view(blocks), self.mapping)
        edges = tuple(sorted({tuple(sorted(pair)) for pair in known_overlaps}))
        if any(left not in entries or right not in entries for left, right in edges):
            raise ValueError("Overlap edge references a block outside the selected view")
        strategy, groups = self._groups(ordered, edges)
        manifest = new_manifest(self.mapping, self.config, fingerprint, "block content, mapping and provenance")
        manifest["selected_block_sizes"] = sorted({block.provenance.block_size for block in ordered})
        manifest["known_overlap_edges"] = [[list(left), list(right)] for left, right in edges]
        manifest["split_strategy"] = strategy
        manifest["grouping_field"] = GROUP_FIELDS.get(strategy)
        manifest["candidate_group_count"] = len(groups)
        classes = sorted(self.mapping.label_mapping, key=self.mapping.label_mapping.get)
        manifest["dataset_class_distribution"] = _distribution(
            Counter(entry["original_label"] for entry in entries.values()), classes
        )
        group_support = Counter()
        for keys in groups.values():
            group_support.update({entries[key]["original_label"] for key in keys})
        manifest["class_group_support"] = {label: group_support[label] for label in classes} if groups else None
        manifest["classes_without_three_groups"] = [
            label for label in classes if 0 < group_support[label] < len(PARTITIONS)
        ]
        if not strategy or len(groups) < len(PARTITIONS):
            manifest["limitations"] = [
                "Required verified provenance is missing" if not strategy else "Fewer than three intact groups"
            ]
            if strategy in GROUP_FIELDS:
                manifest["leakage_checks"].update(required_provenance="PASS", unknown_lineage="PASS")
            return seal(manifest)

        if self.config.minimum_overlap > min(manifest["selected_block_sizes"]):
            raise ValueError("Minimum overlap is longer than the smallest selected block")
        assigned = _assign(groups, entries, self.config.ratios, self.config.seed)
        destinations = {key: split for split, keys in assigned.items() for key in keys}
        checks, audit = _content_checks(ordered, destinations, entries, self.mapping,
                                       self.config, groups, edges, scratch_dir)
        group_by_key = {key: group for group, keys in groups.items() for key in keys}
        manifest["leakage_checks"], manifest["leakage_audit"] = checks, audit
        if strategy == "overlap_component":
            checks.update(required_provenance="BLOCKED", unknown_lineage="BLOCKED")
            manifest["limitations"] = ["Overlap components establish known dependency only; independence is unverified"]
        for split, keys in assigned.items():
            actual = len(keys) / len(entries)
            manifest["partitions"][split] = [
                {**entries[key], "group_id": group_by_key[key]} for key in keys
            ]
            manifest["statistics"][split] = {
                "samples": len(keys), "row_occurrences": sum(entries[key]["block_size"] for key in keys),
                "groups": len({group_by_key[key] for key in keys}),
                "actual_ratio": actual, "ratio_deviation": actual - manifest["requested_ratios"][split],
                "classes": _distribution(Counter(entries[key]["original_label"] for key in keys), classes),
            }
        manifest["actual_ratios"] = {split: info["actual_ratio"] for split, info in manifest["statistics"].items()}
        if "FAIL" in checks.values():
            manifest["split_status"] = "REJECTED"
            manifest["limitations"].append("One or more cross-partition leakage checks failed")
        elif strategy != "overlap_component":
            manifest["split_status"] = "PASS"
        return seal(manifest)

    def split(self, blocks, *, known_overlaps=(), scratch_dir=None):
        return self._plan(blocks, known_overlaps, scratch_dir)

    def validate(self, manifest, blocks, *, scratch_dir=None):
        """Rebuild and re-audit from source blocks and compare reproducible content."""
        validate_manifest(manifest)
        edges = [(tuple(left), tuple(right)) for left, right in manifest["known_overlap_edges"]]
        expected = self._plan(blocks, edges, scratch_dir)
        if _assignments_fingerprint(manifest) != _assignments_fingerprint(expected):
            raise ValueError("Manifest does not match dataset, configuration or audited assignments")
        return expected["leakage_checks"]


def new_manifest(mapping, config, dataset_fingerprint, fingerprint_method):
    return {
        "manifest_version": "1.0", "dataset_name": mapping.dataset,
        "dataset_version": mapping.dataset_version, "feature_mapping_version": mapping.mapping_version,
        "feature_mapping_fingerprint": _fingerprint(mapping.to_dict()),
        "config": asdict(config), "random_seed": config.seed,
        "requested_ratios": dict(zip(PARTITIONS, config.ratios)), "actual_ratios": None,
        "dataset_fingerprint": dataset_fingerprint, "dataset_fingerprint_method": fingerprint_method,
        "split_status": "BLOCKED", "split_strategy": None, "grouping_field": None,
        "partitions": {split: [] for split in PARTITIONS}, "statistics": {},
        "leakage_checks": {check: "BLOCKED" for check in CHECKS}, "leakage_audit": None,
        "known_overlap_edges": [], "preprocessing_state": None, "limitations": [],
    }


def _assignments_fingerprint(manifest):
    return _fingerprint({key: value for key, value in manifest.items() if key not in {
        "created_at", "manifest_sha256", "preprocessing_state",
    }})


def seal(manifest):
    manifest["created_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest["manifest_sha256"] = _fingerprint({k: v for k, v in manifest.items() if k not in {
        "created_at", "manifest_sha256",
    }})
    return manifest


def validate_manifest(manifest):
    if not isinstance(manifest, dict) or manifest.get("manifest_version") != "1.0":
        raise ValueError("Unsupported split manifest")
    if manifest.get("manifest_sha256") != _fingerprint({k: v for k, v in manifest.items() if k not in {
        "created_at", "manifest_sha256",
    }}):
        raise ValueError("Split manifest fingerprint mismatch")
    if (not _is_digest(manifest.get("dataset_fingerprint")) or
            not _is_digest(manifest.get("feature_mapping_fingerprint"))):
        raise ValueError("Missing dataset or mapping fingerprint")
    config = SplitConfig(**manifest["config"])
    if manifest["requested_ratios"] != dict(zip(PARTITIONS, config.ratios)) or manifest["random_seed"] != config.seed:
        raise ValueError("Split configuration mismatch")
    checks, partitions = manifest["leakage_checks"], manifest["partitions"]
    if (set(checks) != set(CHECKS) or any(value not in ("PASS", "FAIL", "BLOCKED", "NOT_APPLICABLE")
                                       for value in checks.values()) or set(partitions) != set(PARTITIONS)):
        raise ValueError("Incomplete partitions or leakage checks")
    status = manifest["split_status"]
    if status not in ("PASS", "BLOCKED", "REJECTED"):
        raise ValueError("Unknown split status")
    if status != "PASS" and manifest["preprocessing_state"] is not None:
        raise ValueError("Official preprocessing requires a passing split")
    reference = manifest["preprocessing_state"]
    if reference is not None:
        if (not isinstance(reference, dict) or not _is_digest(reference.get("sha256"))
                or not _is_digest(reference.get("training_dataset_fingerprint"))
                or reference.get("fit_scope") != "TRAIN_ONLY"
                or type(reference.get("training_row_count")) is not int
                or reference["training_row_count"] < 1
                or not isinstance(reference.get("path"), str)
                or not reference["path"] or "experimental" in reference["path"].casefold()):
            raise ValueError("Invalid official preprocessing reference")
    if status == "PASS":
        strategy = manifest["split_strategy"]
        if (strategy not in GROUP_FIELDS or manifest["grouping_field"] != GROUP_FIELDS[strategy]
                or any(not partitions[split] for split in PARTITIONS)
                or any(value != "PASS" for key, value in checks.items() if key != "cross_configuration")
                or checks["cross_configuration"] not in ("PASS", "NOT_APPLICABLE")):
            raise ValueError("Passing manifest lacks approved grouping or leakage checks")
        keys = set()
        groups = {}
        for split, rows in partitions.items():
            for row in rows:
                key = row["source_file"], row["block_index"]
                group = row["group_id"]
                if key in keys or groups.setdefault(group, split) != split:
                    raise ValueError("Passing manifest contains block or group leakage")
                keys.add(key)


def save_manifest(manifest, path):
    validate_manifest(manifest)
    with Path(path).open("x", encoding="utf-8", newline="\n") as output:
        output.write(json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    load_manifest(path)


def load_manifest(path):
    manifest = json.loads(Path(path).read_bytes())
    validate_manifest(manifest)
    return manifest
