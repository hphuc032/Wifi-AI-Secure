"""Opt-in PKL smoke test and experimental DATA-07 state generation."""

import os
from pathlib import Path

import pytest

from src.data.cleaning import CleaningConfig, clean_batch
from src.data.feature_mapping import FeatureMapping
from src.data.pickle_loader import iter_pickle_batches
from src.data.preprocessing import DataPreprocessor, PreprocessingConfig


ROOT = os.environ.get("WIFI_ZENODO_ROOT")
ARTIFACTS = Path("data/processed/awid3_feature_fusion")
pytestmark = pytest.mark.skipif(not ROOT, reason="Set WIFI_ZENODO_ROOT to the extracted Zenodo v1 release")


def test_experimental_state_roundtrip_on_three_real_block_lengths(tmp_path):
    root = Path(ROOT)
    mapping = FeatureMapping.load(ARTIFACTS / "feature_mapping.json")
    schema = mapping.to_schema()

    def first_block(length):
        relative = f"data_blocks_w_{length}_rows/{length}_4_attack.pkl"
        raw = next(iter_pickle_batches(root / relative, schema, length, mapping=mapping, dataset_root=root))
        rows, quality = clean_batch(raw, CleaningConfig(schema, invalid_numeric="error"))
        assert len(rows) == length and quality["invalid_numeric_count"] == 0
        assert all(row.provenance.block.block_index == 0 for row in rows)
        return rows

    experimental_rows = first_block(50)
    processor = DataPreprocessor(schema, PreprocessingConfig(scaling="min_max"))
    processor.fit((row.features for row in experimental_rows), fit_scope="EXPERIMENTAL")
    state = tmp_path / "preprocessing_state.experimental.json"
    processor.save(state)
    restored = DataPreprocessor.load(state, expected_schema=schema)
    original_state = restored.to_dict()
    assert original_state["fit_metadata"]["fit_scope"] == "EXPERIMENTAL"
    assert original_state["fit_metadata"]["training_sample_count"] == 50
    assert original_state["schema"]["dataset_version"] == "zenodo_v1"
    for length in (50, 100, 200):
        rows = experimental_rows if length == 50 else first_block(length)
        result = restored.transform_records(rows)
        assert result == processor.transform_records(rows)
        assert result.features.feature_names == schema.feature_names
        assert schema.label_column not in result.features.feature_names
        assert result.features.statistics["input_rows"] == result.features.statistics["output_rows"] == length
        assert result.features.statistics["invalid"] == 0
        assert len(set(result.labels)) == 1
        assert restored.decode_label(result.labels[0]) == result.original_labels[0]
        assert all(item.block.source_capture_id is None for item in result.provenance)
        for size in (17, 64, length):
            outputs = restored.transform_batches((row.features for row in rows), size)
            assert [values for batch in outputs for values in batch.matrix] == result.features.matrix
        assert restored.to_dict() == original_state
        print(f"PASS {length}-row PKL block, {len(schema.feature_names)} ordered features, "
              f"label {result.labels[0]}, stable batch/reload output")
    if artifact := os.environ.get("WIFI_PREPROCESSING_EXPERIMENTAL_STATE"):
        Path(artifact).write_bytes(state.read_bytes())
