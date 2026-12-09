from dataclasses import replace

import numpy as np
import pytest

from src.data.capture_provenance import scan_blocks
from src.data.cleaning import CleaningConfig, clean_batch
from src.data.feature_mapping import FeatureMapping, MappedFeature
from src.data.leakage_audit import audit_split
from src.data.pickle_loader import iter_pickle_batches
from src.data.preprocessing import DataPreprocessor
from src.data.provenance import BlockProvenance, INFERRED, VERIFIED
from test_safe_pickle import numeric_array_pickle


def mapping(width=17, label=16):
    features = tuple(MappedFeature(axis, f"feature_{axis:02d}", "float64", "fixture",
                                   observed_dtypes_by_file=("float",))
                     for axis in range(width) if axis != label)
    return FeatureMapping("fixture", "synthetic fixture", "v1", "1.0", len(features),
                          label, "axis_label", features, {"0": 0, "1": 1},
                          {"0": "Normal", "1": "Other"}, "fixture")


def write_blocks(path, blocks):
    path.parent.mkdir(parents=True, exist_ok=True)
    shape = (len(blocks), len(blocks[0]), len(blocks[0][0]))
    path.write_bytes(numeric_array_pickle(shape, [value for b in blocks for r in b for value in r]))


def test_versioned_mapping_roundtrips_with_neutral_names(tmp_path):
    original = mapping()
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    original.save(first)
    loaded = FeatureMapping.load(first)
    loaded.save(second)
    assert first.read_bytes() == second.read_bytes()
    assert loaded == original and loaded.label_index == 16 and loaded.feature_count == 16
    assert [feature.index for feature in loaded.features] == list(range(16))
    assert all(f.original_name is None and f.verification_status == "UNVERIFIED"
               for f in loaded.features)
    assert loaded.to_schema().feature_names == tuple(f"feature_{i:02d}" for i in range(16))


@pytest.mark.parametrize("change", ["missing", "duplicate", "reordered", "bad_label"])
def test_invalid_mapping_fails(change):
    original = mapping()
    features = original.features
    with pytest.raises(ValueError):
        if change == "missing":
            replace(original, features=features[1:])
        elif change == "duplicate":
            replace(original, features=(features[1],) + features[1:])
        elif change == "reordered":
            replace(original, features=features[::-1])
        else:
            replace(original, label_index=17)


def test_mapped_loader_retains_provenance_and_excludes_label(tmp_path):
    original = mapping(3, 1)
    group = tmp_path / "group"
    path = group / "one.pkl"
    write_blocks(path, [[[0.1, 0, 0.2], [0.3, 0, 0.4]], [[0.5, 1, 0.6], [0.7, 1, 0.8]]])
    schema = original.to_schema()
    batches = iter_pickle_batches(group, schema, 3, mapping=original, dataset_root=tmp_path)
    rows = [record for batch in batches for record in clean_batch(batch, CleaningConfig(schema))[0]]
    fitted = DataPreprocessor(schema).fit(row.features for row in rows)
    transformed = fitted.transform_records(iter(rows))
    assert transformed.features.feature_names == ("feature_00", "feature_02")
    assert transformed.features.matrix[-1] == [0.7, 0.8]
    assert transformed.labels == (0, 0, 1, 1)
    provenance = transformed.provenance[2]
    assert provenance.mapping_version == "1.0"
    assert provenance.source_file == "group/one.pkl" and provenance.row_in_block == 1
    assert provenance.block.block_index == 1 and provenance.block.block_size == 2
    assert provenance.block.source_capture_id is None
    assert provenance.block.provenance_status == "UNRESOLVED"
    with pytest.raises(ValueError, match="Schema differs"):
        next(iter_pickle_batches(path, replace(schema, schema_version="other"), mapping=original))
    write_blocks(path, [[[1, 0, 2.0]]])
    with pytest.raises(ValueError, match="dtype differs"):
        next(iter_pickle_batches(path, schema, mapping=original))


def block(first, length, label):
    return [[float(i), label] for i in range(first, first + length)]


def test_cross_size_sequence_matching_and_half_stride(tmp_path):
    write_blocks(tmp_path / "small" / "a.pkl", [
        block(0, 10, 0), block(0, 10, 0), block(5, 10, 1),
        block(10, 10, 1), block(15, 10, 1),
    ])
    write_blocks(tmp_path / "large" / "b.pkl", [block(-1, 20, 0)])
    write_blocks(tmp_path / "larger" / "c.pkl", [block(-5, 30, 1)])
    first = scan_blocks(tmp_path, 1)
    assert first == scan_blocks(tmp_path, 1)
    small = first["configurations"][0]
    assert small["exact_duplicate_excess"] == 1
    assert small["repeated_feature_sequence_excess"] == 1
    assert small["half_stride_matches"] == 3 and small["adjacent_pairs"] == 4
    assert first["pairs"][0]["smaller_block_count"] == 5
    assert first["pairs"][0]["counts"] == {
        "same_features": 3, "same_features_same_label": 2,
        "same_features_different_label": 1, "partial_only": 1, "near_only": 1,
    }
    assert first["pairs"][1]["counts"]["same_features"] == 5


def prov(i, *, capture=None, sequence=None):
    return BlockProvenance(
        "fixture", "v1", f"block-{i}.pkl", 4, 0, source_capture_id=capture,
        source_sequence_id=sequence, provenance_status=VERIFIED if capture else (
            INFERRED if sequence else "UNRESOLVED"
        ),
        evidence=("synthetic fixture",),
    )


def test_split_audit_rejects_duplicates_overlap_and_capture_group():
    result = audit_split([
        ("train", prov(1, capture="a", sequence="x"), block(0, 4, 0)),
        ("validation", prov(2, capture="a", sequence="x"), block(0, 4, 0)),
        ("test", prov(3, capture="b"), block(2, 4, 1)),
    ], 1, minimum_overlap=2)
    assert result["decision"] == "REJECTED"
    assert result["conflicting_blocks_by_check"] == {
        "capture": 1, "source_sequence": 1, "exact_block": 1,
        "overlap": 2, "same_feature_block": 1,
    }


def test_split_audit_blocks_unknown_and_handles_stream(tmp_path):
    def incoming():
        for i in range(1500):
            yield ("train", "validation", "test")[i % 3], prov(i), np.asarray(block(i * 4, 4, 0))
    result = audit_split(incoming(), 1, minimum_overlap=2, scratch_dir=tmp_path)
    assert result["decision"] == "BLOCKED"
    assert result["blocks_with_unverified_capture_or_session"] == 1500
    assert result["conflicting_blocks_by_check"] == {}
    assert list(tmp_path.iterdir()) == []
    assert result == audit_split(incoming(), 1, minimum_overlap=2, scratch_dir=tmp_path)


def test_split_audit_accepts_disjoint_verified_capture_fixture():
    result = audit_split(
        [(split, prov(i, capture=str(i)), block(i * 4, 4, 0))
         for i, split in enumerate(("train", "validation", "test"))],
        1, minimum_overlap=2,
    )
    assert result["decision"] == "PASS"
