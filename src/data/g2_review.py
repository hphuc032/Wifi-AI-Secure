"""Verify the pinned G2 pilot. This command cannot authorize a release."""
import argparse
import hashlib
import io
import json
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .feature_mapping import FeatureMapping
from .g2_pilot import EVIDENCE, SOURCE_FIELDS, digest, load_window, require
from .splitter import CHECKS, load_manifest, overlap_components

PIN = "7efbcfd181ea8bac1a6eafe6162343ac826a1872f33beed782291dfbf88986e0"
METHODS = {
    "block_identity": "Compare release block keys across partitions",
    "exact_rows": "Compare canonical row hashes across partitions",
    "exact_sequences": "Compare full and feature-only sequences",
    "overlapping_sequences": "Compare known edges and ordered overlaps of at least 25 rows",
    "group_integrity": "Check capture/session/sequence and component isolation",
    "conflicting_labels": "Compare labels for identical feature content",
    "cross_configuration": "Check linked views across partitions",
    "required_provenance": "Require evidence-backed source identifiers and coordinates",
    "unknown_lineage": "Reject unresolved source relationships",
}


def checksums(archive, name):
    return {path: sha for sha, path in
            (line.split(maxsplit=1) for line in archive.read(name).decode().splitlines())}


def verify(archive, root, output):
    for name, sha in checksums(archive, "OUTPUT_SHA256SUMS.txt").items():
        require(hashlib.sha256(archive.read(name)).hexdigest() == sha, "OUTPUT_HASH")
    report = json.loads(archive.read("report.json"))
    sources = checksums(archive, "SOURCE_CHECKSUMS.txt")
    inventory = json.loads((EVIDENCE / "inventory.json").read_bytes())
    expected = {f["path"]: f["sha256"] for f in inventory["files"] if f["format"] == "pkl"}
    require(len(expected) == 39 and set(expected) == {
        p.relative_to(root).as_posix() for p in root.rglob("*.pkl")
    }, "PKL_SET")
    for name, sha in expected.items():
        require(digest(root / name) == sha == sources["zenodo-v1/" + name], "PKL_HASH")
    mapping_path = EVIDENCE / "feature_mapping.json"
    require(digest(mapping_path) == report["mapping_sha256"], "MAPPING_HASH")
    mapping = FeatureMapping.load(mapping_path)
    baseline = None
    ids = []
    edges = []
    with archive.open("blocks.jsonl") as blocks, (output / "lineage.jsonl").open("x", encoding="utf8", newline="\n") as out:
        for size in (50, 100, 200):
            view = report["windows"][str(size)]
            count = view["blocks"]
            require(view["stride"] == size // 2 and view["adjacent_matches"] == count - 1, "STRIDE")
            item = dict(view, shape=[count, size, 17])
            stream, labels, transitions = load_window(root, item, size, mapping)
            require(labels == view["labels"] and transitions == view["label_change_indices"], "LABEL")
            require(len(stream) == 114000 * 16 and (baseline is None or stream == baseline), "ALIGNMENT")
            baseline = stream
            for index in range(count):
                row = json.loads(next(blocks))
                require((row["source_file"], row["block_index"], row["block_size"], row["pkl_sha256"]) ==
                        (view["path"], index, size, view["sha256"]), "COORDINATE")
                require(all(row[key] is None for key in SOURCE_FIELDS), "LINEAGE")
                key = f"{view['sha256']}:{size}:{index}"
                if ids:
                    # Adjacent half-overlap within views, identical origin across views.
                    edges.append((ids[-1] if index else ids[0], key))
                ids.append(key)
                entry = dict.fromkeys((*SOURCE_FIELDS, "source_start_timestamp", "source_end_timestamp",
                                       "source_file", "source_file_sha256"))
                entry.update(source_dataset_id=row["dataset_id"], block_id=key, window_size=size,
                             stride=size // 2, derived_start=index * (size // 2),
                             derived_file=view["path"], derived_sha256=view["sha256"],
                             provenance_status="UNRESOLVED", evidence_refs=[f"blocks.jsonl#{len(ids)}"])
                print(json.dumps(entry, sort_keys=True), file=out)
        require(not blocks.readline() and len(ids) == 7977, "BLOCK_COUNT")
    components = overlap_components(ids, edges)
    require(len(set(components.values())) == 1, "COMPONENTS")
    manifest = load_manifest(EVIDENCE / "split_manifest.json")
    require(manifest["split_status"] == "BLOCKED" and not any(manifest["partitions"].values()), "SPLIT")
    audit = json.loads((EVIDENCE / "split_leakage_report.json").read_bytes())
    require(audit["checks"] == manifest["leakage_checks"] == dict.fromkeys(CHECKS, "BLOCKED")
            and audit["dataset_fingerprint"] == manifest["dataset_fingerprint"]
            and audit["manifest_sha256"] == manifest["manifest_sha256"], "AUDIT")
    return dict(handoff_sha256=PIN, tool_sha256=digest(Path(__file__)), tool_version="g2-review-1",
                timestamp=datetime.now(timezone.utc).isoformat(), scope="Deauth pilot",
                pkl_hashes_verified=len(expected), decoded_views=3, adjacent_matches=len(ids)-3,
                aligned_feature_rows=len(baseline)//16, derived_components=1, verified_groups=0,
                unresolved_blocks=len(ids), csv_local="NOT_RUN", matching="NOT_RUN",
                lineage_sha256=digest(output / "lineage.jsonl"), g2="BLOCKED",
                split_file_sha256=digest(EVIDENCE / "split_manifest.json"),
                checks={key: dict(status="BLOCKED", executed=False, method=METHODS[key],
                                  threshold="zero violations", findings=None,
                                  input_fingerprint=manifest["dataset_fingerprint"],
                                  evidence_refs=["split_manifest.json", "split_leakage_report.json"])
                        for key in CHECKS})


def run(handoff, root, output):
    data = handoff.read_bytes()
    require(hashlib.sha256(data).hexdigest() == PIN, "HANDOFF_HASH")
    require(not output.exists(), "OUTPUT_EXISTS")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "evidence"
        stage.mkdir()
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            result = verify(archive, root, stage)
        (stage / "provenance_audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("handoff", "pkl-root", "out"):
        parser.add_argument("--" + flag, required=True, type=Path)
    args = parser.parse_args()
    run(args.handoff, args.pkl_root, args.out)
