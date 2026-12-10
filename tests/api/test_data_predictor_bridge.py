from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from src.api.data_predictor_bridge import DataPredictorBridge
from src.api.predictor_integration import (
    FeatureColumn,
    PredictorAdapter,
    PredictorInputError,
    PredictorMetadata,
    PredictorMetadataError,
)
from src.data.feature_mapping import FeatureMapping
from src.data.preprocessing import DataPreprocessor


ARTIFACTS = Path(__file__).resolve().parents[2] / "data/processed/awid3_feature_fusion"
MAPPING = ARTIFACTS / "feature_mapping.json"


@pytest.fixture
def handoff():
    mapping = FeatureMapping.load(MAPPING)
    processor = DataPreprocessor.load(
        ARTIFACTS / "preprocessing_state.experimental.json", expected_schema=mapping.to_schema()
    )
    names = tuple(f"feature_{index:02d}" for index in range(16))
    result = processor.transform([[0.25] * 16], feature_names=names)
    expected = PredictorMetadata(
        model_name="bridge-test",
        model_version="fixture",
        feature_schema_version="1.0",
        preprocessing_version=str(result.preprocessing_version),
        features=tuple(FeatureColumn(name=name, dtype="float") for name in names),
        canonical_labels=tuple(mapping.class_names[str(code)] for code in range(14)),
        confidence_calibrated=False,
        anomaly=None,
    )
    return result, expected


@pytest.mark.parametrize("as_array", [False, True])
@pytest.mark.parametrize("count", [1, 3])
def test_existing_adapter_receives_exact_rows(handoff, as_array, count):
    result, expected = handoff
    matrix = np.arange(count * 16, dtype=np.float64).reshape(count, 16) / 8
    if count > 1:
        matrix[-1] = matrix[0]
    original = matrix.copy()
    data = matrix if as_array else matrix.tolist()
    if not as_array and count == 1:
        data = result.matrix  # Exercise actual DATA output produced by the supplied state.
        original = np.array(data)
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    batch = bridge.prepare(replace(result, matrix=data))
    fake = Mock(spec=["metadata", "predict"])
    fake.metadata = expected
    fake.predict.return_value = [
        dict(predicted_label=expected.canonical_labels[0], model_name=expected.model_name,
             model_version=expected.model_version)
    ] * count

    records = PredictorAdapter(fake, expected=expected).predict(batch)

    fake.predict.assert_called_once_with(tuple(tuple(row) for row in original.tolist()))
    assert all(type(value) is float for row in batch.rows for value in row)
    assert batch.feature_names == tuple(column.name for column in expected.features)
    assert len(records) == count
    np.testing.assert_array_equal(data, original)


class ArraySubclass(np.ndarray):
    pass


@pytest.mark.parametrize(("matrix", "message"), [
    (np.zeros((1, 15)), "N x 16"),
    (np.zeros((1, 17)), "N x 16"),
    (np.zeros((1, 16), dtype=np.float32), "float64"),
    (np.zeros((1, 16), dtype=object), "float64"),
    (np.full((1, 16), np.nan), "NaN or Infinity"),
    (np.full((1, 16), np.inf), "NaN or Infinity"),
    (np.full((1, 16), -np.inf), "NaN or Infinity"),
    (np.ma.masked_array(np.full((1, 16), np.nan), mask=True), "subclasses"),
    (np.zeros((1, 16)).view(ArraySubclass), "subclasses"),
    ([[0] * 16], "finite Python floats"),
    ([[0.0] * 15], "16 features"),
])
def test_rejects_invalid_matrix(handoff, matrix, message):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    with pytest.raises(PredictorInputError, match=message):
        bridge.prepare(replace(result, matrix=matrix))


@pytest.mark.parametrize("include_label", [False, True])
def test_rejects_invalid_feature_names(handoff, include_label):
    result, expected = handoff
    names = result.feature_names
    wrong = (*names[:-1], "axis_16") if include_label else names[::-1]
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    with pytest.raises(PredictorInputError, match="in order"):
        bridge.prepare(replace(result, feature_names=wrong))


@pytest.mark.parametrize("empty", [[], np.empty((0, 16), dtype=np.float64)])
def test_empty_batch_does_not_call_predictor(handoff, empty):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    fake = Mock(spec=["metadata", "predict"])
    fake.metadata = expected
    assert PredictorAdapter(fake, expected=expected).predict(
        bridge.prepare(replace(result, matrix=empty))
    ) == []
    fake.predict.assert_not_called()


def test_batch_limit_before_finiteness_scan(handoff):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical", max_rows=1)
    with pytest.raises(PredictorInputError, match="maximum is 1"):
        bridge.prepare(replace(result, matrix=np.full((2, 16), np.nan)))


@pytest.mark.parametrize("as_array", [False, True])
@pytest.mark.parametrize("count", [4096, 4097])
def test_default_batch_boundary(handoff, as_array, count):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    matrix = np.zeros((count, 16), dtype=np.float64)
    if count == 4097:
        matrix[-1, -1] = np.nan  # Limit error must take precedence over value validation.
    data = matrix if as_array else matrix.tolist()
    if count == 4097:
        with pytest.raises(PredictorInputError, match="4097 rows; maximum is 4096"):
            bridge.prepare(replace(result, matrix=data))
    else:
        assert len(bridge.prepare(replace(result, matrix=data)).rows) == 4096


@pytest.mark.parametrize("as_array", [False, True])
def test_prepared_rows_are_independent_of_caller_mutation(handoff, as_array):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    first = tuple(float(index) for index in range(16))
    second = tuple(-value for value in first)
    rows = (first, second, first)
    data = np.array(rows) if as_array else [list(row) for row in rows]

    batch = bridge.prepare(replace(result, matrix=data))
    data[0][1] = 99.0

    assert batch.rows == rows


def test_numpy_converts_the_same_snapshot_it_validates(handoff, monkeypatch):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    data = np.arange(16, dtype=np.float64).reshape(1, 16)
    original = tuple(data[0].tolist())
    isfinite = np.isfinite

    def check(snapshot):
        assert not np.shares_memory(snapshot, data)
        finite = isfinite(snapshot)
        data[0, 0] = np.nan
        return finite

    monkeypatch.setattr(np, "isfinite", check)
    assert bridge.prepare(replace(result, matrix=data)).rows == (original,)


def test_list_snapshot_rejects_wide_row(handoff):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    with pytest.raises(PredictorInputError, match="row 0 must contain 16 features"):
        bridge.prepare(replace(result, matrix=[[0.0] * 17]))


@pytest.mark.parametrize("eol", [b"\n", b"\r\n"])
def test_accepts_mapping_checkout_line_endings(handoff, tmp_path, eol):
    _, expected = handoff
    copy = tmp_path / "mapping.json"
    copy.write_bytes(MAPPING.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", eol))
    DataPredictorBridge(copy, expected=expected, mode="technical")


def test_rejects_mapping_checksum_mismatch(handoff, tmp_path):
    _, expected = handoff
    copy = tmp_path / "mapping.json"
    copy.write_bytes(MAPPING.read_bytes() + b" ")
    with pytest.raises(PredictorMetadataError, match="checksum"):
        DataPredictorBridge(copy, expected=expected, mode="technical")


def test_rejects_mapping_over_size_limit_before_checksum(handoff, tmp_path):
    _, expected = handoff
    copy = tmp_path / "mapping.json"
    copy.write_bytes(b" " * (64 * 1024 + 1))
    with pytest.raises(PredictorMetadataError, match="mapping exceeds 65536 bytes"):
        DataPredictorBridge(copy, expected=expected, mode="technical")


def test_rejects_incompatible_transformed_schema(handoff):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    schema = result.metadata["schema"] | {"schema_version": "unexpected"}
    with pytest.raises(PredictorInputError, match="schema"):
        bridge.prepare(replace(result, metadata=result.metadata | {"schema": schema}))


def test_rejects_wrong_preprocessing_version(handoff):
    result, expected = handoff
    expected = expected.model_copy(update={"preprocessing_version": "unexpected"})
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="technical")
    with pytest.raises(PredictorInputError, match="version"):
        bridge.prepare(result)


def test_official_mode_rejects_existing_experimental_state(handoff):
    result, expected = handoff
    bridge = DataPredictorBridge(MAPPING, expected=expected, mode="official")
    assert result.metadata["fit_metadata"]["fit_scope"] == "EXPERIMENTAL"
    with pytest.raises(PredictorInputError, match="TRAIN_ONLY"):
        bridge.prepare(result)
