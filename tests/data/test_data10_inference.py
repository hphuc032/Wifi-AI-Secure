"""DATA-10 tests through the inference entry point and model boundary."""

import hashlib
import json
from dataclasses import replace

import numpy as np
import pytest

from src.data.cleaning import CleanRecord
from src.data.inference_transform import InferenceTransformer, validate_model_input
from src.data.loader import Provenance
from src.data.preprocessing import DataPreprocessor, PreprocessingConfig
from test_preprocessing_contract import SCHEMA, TRAIN


@pytest.fixture
def artifact(tmp_path):
    state = tmp_path / "fitted.json"
    fitted = DataPreprocessor(SCHEMA, PreprocessingConfig(categorical_encoding="one_hot",
                                                           unknown_category="ignore")).fit(TRAIN)
    fitted.save(state)
    return state, tuple(fitted.to_dict()["feature_names"])


def loader(artifact, **options):
    path, names = artifact
    return InferenceTransformer(path, **({"expected_schema": SCHEMA, "model_feature_names": names} | options))


def test_checksum_no_refit_and_immutable_input(artifact, monkeypatch):
    path, names = artifact
    saved = path.read_bytes()

    def forbidden(*args, **kwargs):
        pytest.fail("inference attempted to fit")

    monkeypatch.setattr(DataPreprocessor, "fit", forbidden)
    monkeypatch.setattr(DataPreprocessor, "fit_transform", forbidden)
    api = loader(artifact, expected_state_sha256=hashlib.sha256(saved).hexdigest())
    rows = [{"length": None, "protocol": "never seen"}]
    result = api.transform(rows)
    assert result == api.transform(rows)
    assert result.feature_names == names
    assert result.statistics["missing"] == result.statistics["imputed"] == 1
    assert result.statistics["unknown_category"] == 1
    assert result.statistics["by_feature"]["missing"] == {"length": 1}
    assert result.feature_schema_version == result.feature_mapping_version == "1.0"
    assert result.preprocessing_version == 2
    assert rows == [{"length": None, "protocol": "never seen"}] and path.read_bytes() == saved
    with pytest.raises(ValueError, match="checksum mismatch"):
        loader(artifact, expected_state_sha256="0" * 64)


@pytest.mark.parametrize("size", [1, 16, 256, 1024])
def test_batches_are_ordered_bounded_and_equivalent(artifact, size):
    api = loader(artifact)
    rows = [{"length": i, "protocol": "A"} for i in range(2051)]
    consumed = 0

    def once():
        nonlocal consumed
        for row in rows:
            consumed += 1
            yield row

    batches = api.transform_batches(once(), size)
    first = next(batches)
    assert consumed == size
    assert first.matrix + [row for result in batches for row in result.matrix] == api.transform(rows).matrix
    assert api.transform([]).matrix == []
    assert list(api.transform_batches(iter(()), size)) == []


def test_batches_snapshot_reused_generator_mapping(artifact):
    api = loader(artifact)

    def reused_rows():
        row = {"length": 0, "protocol": "A"}
        for value in range(5):
            row["length"] = value
            yield row

    expected = api.transform(reused_rows()).matrix
    assert [row[0] for row in expected] == list(range(5))
    batches = list(api.transform_batches(reused_rows(), batch_size=3))
    assert [len(batch.matrix) for batch in batches] == [3, 2]
    assert [row for batch in batches for row in batch.matrix] == expected


def test_explicit_input_stage_and_labeled_alignment(artifact):
    api = loader(artifact)
    source = Provenance("fixture.csv", 7)
    rows = [CleanRecord(TRAIN[0], "normal", source), CleanRecord(TRAIN[1], "other", source)]
    result = api.transform_records(rows)
    assert (result.labels, result.original_labels, result.provenance) == ((0, 1), ("normal", "other"), (source, source))
    for transformed in (result, result.features):
        with pytest.raises(ValueError, match="already-transformed"):
            api.transform(transformed)
        with pytest.raises(ValueError, match="already-transformed"):
            list(api.transform_batches(transformed))
        with pytest.raises(ValueError, match="already-transformed"):
            api.transform_records(transformed)
    for label in (None, " ", "unknown"):
        with pytest.raises(ValueError, match="labeled input"):
            api.transform_records([CleanRecord(TRAIN[0], label, source)])


@pytest.mark.parametrize("columns", [
    ("length",), ("length", "protocol", "sensitive-extra"), ("length", "length"),
    ("protocol", "length"), ("length", ""),
])
def test_named_array_headers_are_strict_and_errors_redacted(artifact, columns):
    api = loader(artifact)
    with pytest.raises(ValueError, match="columns/order") as caught:
        api.transform(np.empty((0, 2)), feature_names=columns)
    assert "sensitive-extra" not in str(caught.value)


def test_arrays_and_dataframe_like(artifact):
    api = loader(artifact)
    values = np.array([[2, "A"]], dtype=object)
    assert api.transform(values, feature_names=SCHEMA.feature_names) == api.transform([{"length": 2, "protocol": "A"}])
    with pytest.raises(ValueError, match="explicit feature_names"):
        api.transform(values)
    with pytest.raises(ValueError, match="two-dimensional"):
        api.transform(values.ravel(), feature_names=SCHEMA.feature_names)

    class Frame:
        columns = SCHEMA.feature_names

        def itertuples(self, *, index, name):
            assert not index and name is None
            return iter([(2, "A")])

    assert api.transform(Frame()) == api.transform(values, feature_names=SCHEMA.feature_names)


@pytest.mark.parametrize("value", ["sensitive-value", True, float("inf"), -float("inf"), 10**400])
def test_invalid_values_fail_in_later_batch_without_leaking_value(artifact, value):
    api = loader(artifact)
    rows = [TRAIN[0], {"length": value, "protocol": "A"}]
    batches = api.transform_batches(rows, 1)
    assert len(next(batches).matrix) == 1
    with pytest.raises(ValueError, match="batch 2: Row 1: Invalid numeric") as caught:
        next(batches)
    assert "sensitive-value" not in str(caught.value)
    assert api.transform(TRAIN).matrix


@pytest.mark.parametrize("size", [0, -1, False, 1.5])
def test_invalid_batch_size(artifact, size):
    with pytest.raises(ValueError, match="positive integer"):
        list(loader(artifact).transform_batches(iter(TRAIN), size))


def test_value_policies_and_quality(tmp_path):
    path = tmp_path / "state.json"
    processor = DataPreprocessor(SCHEMA, PreprocessingConfig(invalid_values="impute")).fit(TRAIN)
    processor.save(path)
    api = loader((path, SCHEMA.feature_names))
    result = api.transform([{"length": float("nan"), "protocol": 123},
                            {"length": float("inf"), "protocol": None},
                            {"length": 1e308, "protocol": "A"}])
    assert result.statistics["nan"] == 1 and result.statistics["invalid"] == 2
    assert result.statistics["imputed"] == 2 and result.matrix[-1][0] == 1e308
    with pytest.raises(ValueError, match="Unknown category"):
        api.transform([{"length": 2, "protocol": "sensitive-category"}])


def test_scope_and_versions_are_explicit(artifact, tmp_path):
    path = tmp_path / "experimental.json"
    fitted = DataPreprocessor(SCHEMA).fit(TRAIN, fit_scope="EXPERIMENTAL")
    fitted.save(path)
    with pytest.raises(ValueError, match="TRAIN_ONLY"):
        loader((path, SCHEMA.feature_names))
    assert loader((path, SCHEMA.feature_names), mode="technical").fit_scope == "EXPERIMENTAL"
    for schema in (replace(SCHEMA, schema_version="wrong"), replace(SCHEMA, metadata={"mapping_version": "wrong"})):
        with pytest.raises(ValueError, match="Saved schema"):
            loader(artifact, expected_schema=schema)
    legacy = fitted.to_dict()
    legacy["format_version"] = 1
    del legacy["fit_metadata"]
    path.write_text(json.dumps(legacy), encoding="utf-8")
    with pytest.raises(ValueError, match="TRAIN_ONLY"):
        loader((path, SCHEMA.feature_names), mode="technical")


@pytest.mark.parametrize("field", ["json", "numeric", "categories", "feature_names"])
def test_invalid_state_fails_before_input(artifact, field):
    path, _ = artifact
    data = json.loads(path.read_bytes())
    if field == "numeric":
        data[field]["length"]["scale"] = 0
    elif field == "categories":
        data[field]["protocol"] = [None, "Z", "Z"]
    elif field == "feature_names":
        data[field].reverse()
    path.write_text("{" if field == "json" else json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="preprocessing state"):
        loader(artifact)


def test_model_names_width_and_finite_values(artifact):
    api = loader(artifact)
    result = api.transform(TRAIN)
    names = result.feature_names
    for wrong in (SCHEMA.feature_names, names[:-1], names + ("extra",), names[::-1]):
        with pytest.raises(ValueError, match="model schema"):
            loader(artifact, model_feature_names=wrong)
    assert validate_model_input(result, names) is result
    for matrix in ([result.matrix[0][:-1]], [[float("nan"), *result.matrix[0][1:]]], np.array([1.0])):
        with pytest.raises(ValueError, match="model input"):
            validate_model_input(replace(result, matrix=matrix), names)
