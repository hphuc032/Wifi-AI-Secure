"""Offline integrity checks for a future handoff. Integrity alone never grants G2."""
from .g2_pilot import digest, require
from .splitter import CHECKS, PARTITIONS, load_manifest

MEMBERS = {
    "dataset_manifest.json", "source_inventory.json", "feature_schema.json",
    "feature_mapping.json", "split_manifest.json", "split_leakage_report.json",
    "provenance_manifest.json", "preprocessing_state.official.json", "DATASET_RELEASE_REPORT.md",
}


def verify_files(root, expected_index_sha256):
    """Require a separately pinned index and a flat, closed artifact set."""
    index = root / "release_checksums.sha256"
    require(not index.is_symlink() and digest(index) == expected_index_sha256, "INDEX_HASH")
    entries = index.read_text(encoding="utf8").splitlines()
    require(len(entries) == len(MEMBERS), "INDEX_COUNT")
    expected = {}
    for line in entries:
        sha, name = line.split("  ", 1)
        require(name in MEMBERS and name not in expected, "INDEX_MEMBER")
        expected[name] = sha
    require({p.name for p in root.iterdir()} == MEMBERS | {index.name}, "RELEASE_CONTENTS")
    for name, sha in expected.items():
        path = root / name
        require(not path.is_symlink() and path.is_file() and digest(path) == sha, "MEMBER_HASH")
    return expected


def check_split(path):
    split = load_manifest(path)
    require(split["split_status"] == "PASS" and all(split["partitions"][p] for p in PARTITIONS),
            "SPLIT_BLOCKED")
    require(all(split["leakage_checks"][key] == "PASS" for key in CHECKS), "AUDIT_BLOCKED")
    require((split["preprocessing_state"] or {}).get("fit_scope") == "TRAIN_ONLY", "STATE_BLOCKED")
    return split
