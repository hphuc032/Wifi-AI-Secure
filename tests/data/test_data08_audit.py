import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from src.data.capture_provenance import evidence_report, scan_blocks
from src.data.data08_audit import audit_approved_split, build_reports, label_distribution
from src.data.feature_mapping import FeatureMapping
from src.data.leakage_audit import assigned_pkl_blocks, audit_split
from src.data.splitter import DatasetSplitter, SplitConfig, _fingerprint, new_manifest, seal
from test_safe_pickle import numeric_array_pickle
from test_splitter import block, fixture, mapping


def test_class_balance_missing_and_verified_support():
    mp = mapping()
    assert label_distribution({"0": 4, "1": 4}, mp)["imbalance_ratio"] == 1
    result = label_distribution({"0": 1000, "1": 1}, mp, independent_groups={"0": 5, "1": 1})
    assert result["majority_classes"] == ["0"]
    assert result["minority_classes"] == result["below_minority_threshold"] == ["1"]
    assert result["insufficient_group_classes"] == ["1"] and result["missing_classes"] == ["2"]
    assert label_distribution({"0": 1}, mp)["independent_group_support"] is None
    for counts in ({}, {"0": -1}, {"unknown": 1}):
        with pytest.raises(ValueError, match="Class counts"):
            label_distribution(counts, mp)


@pytest.mark.parametrize("field", ["source_capture_id", "source_session_id", "source_sequence_id"])
def test_approved_split_requires_complete_verified_independent_identity(field):
    mp = mapping()
    rows = fixture(field)
    manifest = DatasetSplitter(mp, SplitConfig(minimum_overlap=2)).split(rows)
    result = audit_approved_split(manifest, mp, reversed(rows))
    assert result["status"] == ("BLOCKED" if field == "source_sequence_id" else "PASS")
    assert result["checks"]["cross_configuration"] == "NOT_APPLICABLE"
    with pytest.raises(ValueError, match="missing"):
        audit_approved_split(manifest, mp, rows[:-1])
    with pytest.raises(ValueError, match="differs"):
        altered = replace(rows[0], values=rows[0].values + [999, 0])
        audit_approved_split(manifest, mp, [altered, *rows[1:]])


def test_blocked_manifest_does_not_consume_stream_or_trust_inferred_identity():
    mp = mapping()
    rows = [block(i, source_capture_id=str(i)) for i in range(5)]
    rows = [replace(row, provenance=replace(row.provenance, provenance_status="INFERRED")) for row in rows]
    manifest = DatasetSplitter(mp, SplitConfig(minimum_overlap=2)).split(rows)
    assert manifest["split_status"] == "BLOCKED"

    def unavailable():
        raise AssertionError("Must not inspect blocks for blocked manifest")
        yield

    result = audit_approved_split(manifest, mp, unavailable())
    assert result["status"] == "BLOCKED"
    assert set(result["checks"].values()) == {"BLOCKED"}
    manifest["split_status"] = "PASS"
    with pytest.raises(ValueError, match="fingerprint"):
        audit_approved_split(manifest, mp)


def test_incomplete_overlap_and_mixed_block_labels_are_rejected():
    one = block(1, source_capture_id="A")
    with pytest.raises(ValueError, match="exceeds block length"):
        audit_split([("train", one.provenance, one.values)], 1, minimum_overlap=3)
    mixed = one.values.copy()
    mixed[1, 1] = 2
    with pytest.raises(ValueError, match="finite label per block"):
        audit_split([("train", one.provenance, mixed)], 1, minimum_overlap=2, partition_checks=True)


def test_strict_audit_detects_same_split_conflicts_and_reports_witness():
    rows = [block(0, source_capture_id="A"), block(1, source_capture_id="A", number=0, label=1),
            block(2, source_capture_id="B"), block(3, source_capture_id="C")]
    mp = mapping()
    manifest = DatasetSplitter(mp, SplitConfig(minimum_overlap=2)).split(rows)
    assert manifest["split_status"] == "PASS"  # Existing DATA-06 check only compares across partitions.
    result = audit_approved_split(manifest, mp, rows)
    assert result["status"] == "FAIL" and result["checks"]["label_conflict"] == "FAIL"
    example = next(x for x in result["observed"]["examples"] if x["kind"] == "conflicting_label")
    assert {example["first"][1], example["conflicting"][1]} == {"file-0.pkl", "file-1.pkl"}


def test_exact_and_cross_configuration_issues_include_witnesses():
    rows = [block(0, source_capture_id="A"), block(1, source_capture_id="B", number=0),
            block(2, source_capture_id="C", size=4, label=1, number=-1)]
    result = audit_split(((split, row.provenance, row.values)
                          for split, row in zip(("train", "validation", "test"), rows)),
                         1, minimum_overlap=2, partition_checks=True, strict_labels=True)
    assert result["decision"] == "REJECTED"
    assert {"exact_row", "exact_block", "same_feature_block", "overlap", "cross_configuration",
            "conflicting_label"} <= set(result["conflicting_blocks_by_check"])
    assert {"cross_configuration", "conflicting_label"} <= {item["kind"] for item in result["examples"]}


def test_audit_catches_identity_collisions_even_with_distinct_manifest_group_ids():
    mp = mapping()
    rows = fixture()
    manifest = DatasetSplitter(mp, SplitConfig(minimum_overlap=2)).split(rows)
    train = manifest["partitions"]["train"][0]
    test = manifest["partitions"]["test"][0]
    collision = train["provenance"]["source_capture_id"]
    test["provenance"]["source_capture_id"] = collision
    rows = [replace(row, provenance=replace(row.provenance, source_capture_id=collision))
            if row.provenance.source_file == test["source_file"] else row for row in rows]
    result = audit_approved_split(seal(manifest), mp, rows)
    assert result["status"] == "FAIL"
    assert result["checks"]["capture"] == "FAIL"


def test_report_regeneration_and_incomplete_inventory(tmp_path):
    raw, inputs = tmp_path / "raw", tmp_path / "inputs"
    raw.mkdir()
    inputs.mkdir()
    mp = replace(mapping(), dataset="awid3_feature_fusion", dataset_version="zenodo_v1")
    mp.save(inputs / "feature_mapping.json")
    files = []
    quality_files = []
    for i, length in enumerate((2, 4)):
        name = f"file-{i}.pkl"
        payload = numeric_array_pickle((1, length, 2),
                                        [item for n in range(length) for item in (float(n), i)])
        (raw / name).write_bytes(payload)
        files.append({"path": name, "format": "pkl", "shape": [1, length, 2],
                      "sha256": hashlib.sha256(payload).hexdigest()})
        quality_files.append({"path": name, "sample_count": 1, "row_count": length,
                              "duplicate_rows_within_file": 0})
    inventory = {"files": files, "file_count": 2, "duplicate_files": {},
                 "dataset_version": "v1", "dataset_source": mp.dataset_source}
    provenance = evidence_report(scan_blocks(raw, 1))
    quality = {"dataset_version": "v1", "dataset_source": mp.dataset_source, "files": quality_files,
               "groups": [{"block_sequence_length": size,
                           "label": {"class_frequency_by_sequence": {str(i): 1}}}
                          for i, size in enumerate((2, 4))],
               "summary": {"duplicate_rows_within_files": 0, "rows_shared_between_files_in_group": 0,
                           "rows_shared_between_block_groups": 0, "near_duplicate_candidates": {}}}
    manifest = seal(new_manifest(mp, SplitConfig(), _fingerprint({x["path"]: x["sha256"] for x in files}),
                                 "fixture member digests"))
    split = {"checks": manifest["leakage_checks"], "manifest_sha256": manifest["manifest_sha256"],
             "dataset_fingerprint": manifest["dataset_fingerprint"]}
    for name, value in (("inventory", inventory), ("provenance_report", provenance), ("quality_report", quality),
                        ("split_manifest", manifest), ("split_leakage_report", split),
                        ("leakage_audit", {"decision": "REJECTED"})):
        (inputs / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    first = build_reports(raw, inputs, created_at="fixture-time-1")
    (inputs / "leakage_audit.json").write_text(json.dumps(first["leakage_audit"]), encoding="utf-8")
    second = build_reports(raw, inputs, created_at="fixture-time-2")
    assert [item["content_sha256"] for item in first.values()] == [item["content_sha256"] for item in second.values()]
    assert first["overlap_analysis_report"]["examples"]["containment_2_4"]
    assert first["duplicate_analysis_report"]["examples"]["feature_row_label_conflict"]
    assert first["leakage_audit"]["split_certification"]["status"] == "BLOCKED"
    (raw / "file-0.pkl").write_bytes(b"inconsistent")
    with pytest.raises(ValueError, match="checksum mismatch"):
        build_reports(raw, inputs)


@pytest.mark.skipif(not os.environ.get("WIFI_ZENODO_ROOT"), reason="Set WIFI_ZENODO_ROOT for PKL")
def test_real_cross_configuration_content_never_certifies_unknown_lineage():
    mp = FeatureMapping.load(Path("data/processed/awid3_feature_fusion/feature_mapping.json"))
    assignments = [{"source_file": f"data_blocks_w_{size}_rows/{size}_4_attack.pkl",
                    "block_index": 0, "split": split}
                   for size, split in zip((50, 100, 200), ("train", "validation", "test"))]
    result = audit_split(assigned_pkl_blocks(os.environ["WIFI_ZENODO_ROOT"], mp, assignments),
                         mp.label_index, minimum_overlap=25, partition_checks=True, strict_labels=True)
    assert result["decision"] == "REJECTED"
    assert result["capture_based_split"] == "BLOCKED"
    assert result["blocks_with_unverified_capture_or_session"] == 3
    assert result["conflicting_blocks_by_check"]["cross_configuration"] > 0
