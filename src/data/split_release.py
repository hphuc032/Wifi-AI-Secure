"""Verify release evidence and publish a fail-closed DATA-06 manifest for Zenodo v1."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from .feature_mapping import FeatureMapping
from .inventory import dataset_files
from .splitter import SplitConfig, _distribution, _fingerprint, new_manifest, save_manifest, seal


def build_release_manifest(root, artifacts, config=SplitConfig()):
    root, artifacts = Path(root), Path(artifacts)
    mapping = FeatureMapping.load(artifacts / "feature_mapping.json")
    inventory = json.loads((artifacts / "inventory.json").read_bytes())
    report = json.loads((artifacts / "provenance_report.json").read_bytes())
    archived = {item["path"]: item for item in inventory["files"]}
    measured = {item["source_file"]: item for item in report["files"]}
    if (mapping.dataset_version != "zenodo_v1" or report["dataset_version"] != mapping.dataset_version
            or inventory["dataset_version"] != "v1" or report["capture_based_split"] != "BLOCKED"
            or measured.keys() != {name for name, item in archived.items() if item["format"] == "pkl"}):
        raise ValueError("Inventory or provenance evidence does not match the blocked Zenodo release")
    paths = {path.relative_to(root).as_posix(): path for path in dataset_files(root)}
    if archived.keys() != paths.keys():
        raise ValueError("Extracted release inventory mismatch")
    for name, path in paths.items():
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != archived[name]["sha256"]:
                raise ValueError(f"Extracted file SHA-256 mismatch: {name}")
    sizes = {item["block_size"] for item in report["configurations"]}
    if config.block_sizes and not set(config.block_sizes) <= sizes:
        raise ValueError("Unknown Zenodo block view")
    views = config.block_sizes or tuple(sorted(sizes))
    selected = [f for f in measured.values() if f["block_size"] in views]
    if any(f["capture_provenance_status"] != "UNRESOLVED" or
           archived[f["source_file"]]["shape"][:2] != [f["blocks"], f["block_size"]]
           for f in selected):
        raise ValueError("Provenance or shape differs from the release evidence")
    release_hash = _fingerprint({name: value["sha256"] for name, value in sorted(archived.items())})
    result = new_manifest(mapping, config, release_hash, "canonical JSON of relative member paths and verified SHA-256")
    candidates = []
    for size in views:
        files = [item for item in selected if item["block_size"] == size]
        counts = Counter()
        for source in files:
            counts.update({str(int(float(code))): count for code, count in source["label_counts_by_block"].items()})
        classes = sorted(mapping.label_mapping, key=mapping.label_mapping.get)
        if set(counts) != set(classes) or sum(counts.values()) != sum(f["blocks"] for f in files):
            raise ValueError("Class counts differ from the release mapping or inventory")
        candidates.append({
            "block_size": size, "blocks": sum(f["blocks"] for f in files),
            "row_occurrences": sum(f["blocks"] * size for f in files),
            "files": len(files), "verified_capture_blocks": 0,
            "adjacent_edges": sum(f["half_stride_matches"] for f in files),
            "component_upper_bound_using_adjacent_edges": sum(f["blocks"] - f["half_stride_matches"] for f in files),
            "class_distribution": _distribution(counts, classes),
        })
    result.update(
        selected_block_sizes=list(views), release_views=candidates,
        cross_view_content_evidence=[pair for pair in report["pairs"]
                                     if {pair["smaller_block_size"], pair["larger_block_size"]} <= set(views)],
        provenance_evidence={"verified": report["verified"], "unresolved": report["unresolved"]},
        limitations=[
            "Original capture/session/PCAP identities and source row offsets are unresolved",
            "File and overlap components do not establish independent captures",
            "Partition-scoped checks cannot run without an admissible candidate split",
        ],
    )
    if len(views) == 1:
        result["leakage_checks"]["cross_configuration"] = "NOT_APPLICABLE"
    return seal(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("--block-size", type=int, action="append", default=[])
    args = parser.parse_args()
    if any(path.resolve().is_relative_to(args.root.resolve()) for path in (args.manifest, args.audit)):
        parser.error("Metadata output must be outside the extracted dataset")
    manifest = build_release_manifest(args.root, args.artifacts, SplitConfig(block_sizes=tuple(args.block_size)))
    save_manifest(manifest, args.manifest)
    with args.audit.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps({
            "split_status": manifest["split_status"], "dataset_fingerprint": manifest["dataset_fingerprint"],
            "manifest_sha256": manifest["manifest_sha256"], "checks": manifest["leakage_checks"],
            "limitations": manifest["limitations"],
        }, indent=2) + "\n")


if __name__ == "__main__":
    main()
