import json
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from src.data.feature_mapping import FeatureMapping, MappedFeature
from src.data.leakage_audit import assigned_pkl_blocks
from src.data.provenance import BlockProvenance
from src.data.split_preprocessing import fit_train_state, load_train_state, read_pkl_partition, transform_partition
from src.data.splitter import (
    DatasetSplitter, SplitBlock, SplitConfig, load_manifest, overlap_components, save_manifest, seal,
)
from test_safe_pickle import numeric_array_pickle


def mapping():
    return FeatureMapping("fixture", "synthetic", "v1", "1", 1, 1, "label",
                          (MappedFeature(0, "feature", "float64", "fixture"),),
                          {"0": 0, "1": 1, "2": 2}, {"0": "a", "1": "b", "2": "rare"}, "fixture")


def block(index, *, label=0, number=None, size=2, **identity):
    p = BlockProvenance("fixture", "v1", f"file-{index}.pkl", size, 0,
                        provenance_status="VERIFIED" if identity else "UNRESOLVED",
                        evidence=("synthetic fixture",), **identity)
    values = np.column_stack((np.arange(size) + (index * 10 if number is None else number),
                              np.full(size, label)))
    return SplitBlock(p, values)


def fixture(field="source_capture_id"):
    return [block(i, label=i % 2, **{field: f"id-{i // 2}"}) for i in range(20)]


@pytest.mark.parametrize(("strategy", "field"), [
    ("capture", "source_capture_id"), ("session", "source_session_id"),
    ("source_sequence", "source_sequence_id"),
])
def test_verified_groups_reproducible_with_custom_ratios(strategy, field, tmp_path):
    rows = fixture(field)
    config = SplitConfig(ratios=(0.6, 0.2, 0.2), seed=93, minimum_overlap=2)
    engine = DatasetSplitter(mapping(), config)
    result = engine.split(rows)
    other = engine.split(reversed(rows))
    assert result["manifest_sha256"] == other["manifest_sha256"]
    assert result["split_status"] == "PASS" and result["split_strategy"] == strategy
    assert result["grouping_field"] == field
    assert result["actual_ratios"] == config_ratios(config)
    assert result["leakage_checks"]["cross_configuration"] == "NOT_APPLICABLE"
    assert all(p["classes"]["missing_classes"] == ["2"] for p in result["statistics"].values())
    path = tmp_path / "split.json"
    save_manifest(result, path)
    stored = load_manifest(path)
    assert engine.validate(stored, rows) == result["leakage_checks"]
    edited = json.loads(path.read_bytes())
    edited["dataset_fingerprint"] = "a" * 64
    path.write_text(json.dumps(edited))
    with pytest.raises(ValueError, match="fingerprint"):
        load_manifest(path)


def config_ratios(config):
    return dict(zip(("train", "validation", "test"), config.ratios))


def test_unknown_and_missing_group_are_blocked():
    engine = DatasetSplitter(mapping(), SplitConfig(minimum_overlap=2))
    for rows in ([block(i) for i in range(8)], [*fixture(), block(90)],
                 [block(i, source_capture_id="same") for i in range(8)]):
        result = engine.split(rows)
        assert result["split_status"] == "BLOCKED"
        assert not any(result["partitions"].values())
        assert result["preprocessing_state"] is None
    with pytest.raises(ValueError, match="no blocks"):
        engine.split([])
    with pytest.raises(ValueError, match="Duplicate"):
        engine.split([block(0), block(0)])
    with pytest.raises(ValueError, match="Unknown block label"):
        engine.split([block(0, label=8)])


def test_component_transitivity_and_only_exploratory_partitions():
    rows = [block(i) for i in range(8)]
    keys = [item.block_id for item in rows]
    edges = [(keys[a], keys[b]) for a, b in ((0, 1), (2, 1), (3, 2), (4, 5), (6, 7))]
    assert len(set(overlap_components(keys, edges).values())) == 3
    engine = DatasetSplitter(mapping(), SplitConfig(strategy="overlap_component", minimum_overlap=2))
    assert not any(engine.split(rows)["partitions"].values())
    result = engine.split(rows, known_overlaps=edges)
    assert result["split_status"] == "BLOCKED"
    assert result["candidate_group_count"] == 3
    assert result["leakage_checks"]["required_provenance"] == "BLOCKED"
    assert sorted(p["samples"] for p in result["statistics"].values()) == [2, 2, 4]


def test_stratification_reports_impossible_rare_coverage():
    rows = [block(i, label=int(i == 30) * 2, source_capture_id=f"id-{i // 5}")
            for i in range(31)]
    result = DatasetSplitter(mapping(), SplitConfig(minimum_overlap=2)).split(rows)
    assert result["split_status"] == "PASS"
    assert result["dataset_class_distribution"]["imbalance_ratio"] == 30
    assert result["classes_without_three_groups"] == ["2"]
    assert sum("2" in value["classes"]["missing_classes"] for value in result["statistics"].values()) == 2
    assert sum(value["samples"] for value in result["statistics"].values()) == 31


@pytest.mark.parametrize(("sizes", "second_start", "second_label", "failing"), [
    ((2,), 0, 0, {"exact_rows", "exact_sequences", "overlapping_sequences"}),
    ((2,), 0, 1, {"conflicting_labels", "exact_sequences", "overlapping_sequences"}),
    ((2, 3), -1, 0, {"exact_rows", "cross_configuration", "overlapping_sequences"}),
])
def test_audit_rejects_cross_partition_leakage(sizes, second_start, second_label, failing):
    rows = [block(0, number=0, source_capture_id="a"),
            block(1, number=second_start, size=sizes[-1], label=second_label, source_capture_id="b"),
            block(2, source_capture_id="c")]
    engine = DatasetSplitter(mapping(), SplitConfig(block_sizes=sizes, minimum_overlap=2))
    result = engine.split(rows)
    assert result["split_status"] == "REJECTED"
    assert all(result["leakage_checks"][check] == "FAIL" for check in failing)
    assert result["preprocessing_state"] is None


def test_known_overlap_and_capture_group_never_cross():
    rows = fixture()
    edges = [(rows[0].block_id, rows[3].block_id)]
    result = DatasetSplitter(mapping(), SplitConfig(minimum_overlap=2)).split(rows, known_overlaps=edges)
    partitions = {row["source_file"]: split for split, entries in result["partitions"].items() for row in entries}
    assert len({partitions[f"file-{i}.pkl"] for i in range(4)}) == 1


def test_rejects_manifest_with_group_crossing_and_recomputed_seal(tmp_path):
    engine = DatasetSplitter(mapping(), SplitConfig(minimum_overlap=2))
    result = engine.split(fixture())
    partitions = result["partitions"]
    partitions["test"].append(partitions["train"].pop())
    with pytest.raises(ValueError, match="group leakage"):
        save_manifest(seal(result), tmp_path / "split.json")


def test_official_state_is_fit_only_on_train_and_tied_to_manifest(tmp_path):
    rows = fixture()
    mp = mapping()
    engine = DatasetSplitter(mp, SplitConfig(minimum_overlap=2))
    manifest = engine.split(rows)
    path, state = tmp_path / "split.json", tmp_path / "state.json"
    save_manifest(manifest, path)
    experimental = tmp_path / "preprocessing_state.experimental.json"
    experimental.write_text("preserve")
    with pytest.raises(ValueError, match="distinct official"):
        fit_train_state(engine, path, rows, experimental)
    assert experimental.read_text() == "preserve"
    fitted = fit_train_state(engine, path, rows, state)
    model = load_train_state(tmp_path, fitted, mp)
    first = model.to_dict()
    keys = {entry["source_file"] for entry in fitted["partitions"]["train"]}
    train = np.concatenate([row.values[:, 0] for row in rows if row.provenance.source_file in keys])
    assert model.to_dict()["numeric"]["feature"]["fill"] == pytest.approx(train.mean())
    assert len(train) == fitted["preprocessing_state"]["training_row_count"]
    for split in ("train", "validation", "test"):
        batches = list(transform_partition(tmp_path, fitted, mp, rows, split))
        assert sum(len(batch.labels) for batch in batches) == fitted["statistics"][split]["row_occurrences"]
        assert all(batch.features.feature_names == ("feature",) for batch in batches)
        assert model.to_dict() == first
    changes = [replace(rows[0], values=rows[0].values + [500, 0]), *rows[1:]]
    with pytest.raises(ValueError, match="does not match"):
        engine.validate(fitted, changes)
    state.write_bytes(state.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="checksum"):
        load_train_state(tmp_path, fitted, mp)


def test_read_selected_pkl_partition_checks_content(tmp_path):
    mp = mapping()
    rows = fixture()
    result = DatasetSplitter(mp, SplitConfig(minimum_overlap=2)).split(rows)
    wanted = {entry["source_file"] for entry in result["partitions"]["test"]}
    for row in rows:
        if row.provenance.source_file in wanted:
            path = tmp_path / row.provenance.source_file
            path.write_bytes(numeric_array_pickle((1, 2, 2), row.values.ravel().tolist()))
    loaded = list(read_pkl_partition(tmp_path, result, mp, "test"))
    assert {row.provenance.source_file for row in loaded} == wanted
    assert all(row.provenance.source_capture_id for row in loaded)
    path = tmp_path / loaded[0].provenance.source_file
    path.write_bytes(numeric_array_pickle((1, 2, 2), [99, 0, 98, 0]))
    with pytest.raises(ValueError, match="differs from audited"):
        list(read_pkl_partition(tmp_path, result, mp, "test"))


@pytest.mark.skipif(not os.environ.get("WIFI_ZENODO_ROOT"), reason="Set WIFI_ZENODO_ROOT for PKL smoke")
def test_real_views_refuse_official_split(tmp_path):
    base = Path("data/processed/awid3_feature_fusion")
    mp = FeatureMapping.load(base / "feature_mapping.json")
    entries = [{"source_file": f"data_blocks_w_{size}_rows/{size}_4_attack.pkl",
                "block_index": i, "split": split}
               for size in (50, 100, 200) for i, split in enumerate(("train", "validation", "test"))]
    rows = [SplitBlock(p, values) for _, p, values in
            assigned_pkl_blocks(os.environ["WIFI_ZENODO_ROOT"], mp, entries)]
    assert mp.to_schema().feature_names == tuple(f"feature_{i:02d}" for i in range(16))
    assert len({row.block_id for row in rows}) == 9
    assert all(row.provenance.source_capture_id is None for row in rows)
    assert all(np.all(row.values[:, mp.label_index] == row.values[0, mp.label_index]) for row in rows)
    for view in ((50,), (100,), (200,), (50, 100, 200)):
        engine = DatasetSplitter(mp, SplitConfig(block_sizes=view))
        manifest = engine.split(rows)
        assert manifest["split_status"] == "BLOCKED"
        assert manifest["leakage_checks"]["required_provenance"] == "BLOCKED"
        path = tmp_path / f"split-{len(view)}-{view[0]}.json"
        save_manifest(manifest, path)
        with pytest.raises(ValueError, match="audited split"):
            fit_train_state(engine, path, rows, tmp_path / "preprocessing_state.json")
        assert not (tmp_path / "preprocessing_state.json").exists()
    print("PASS real Zenodo blocks: 50, 100, 200 and combined scope fail closed; no state created")
