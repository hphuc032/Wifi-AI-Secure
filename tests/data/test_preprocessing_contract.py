"""Regression tests for the DATA-07 preprocessing contract."""

import json
from dataclasses import replace

import numpy as np
import pytest

from src.data.cleaning import CleanRecord
from src.data.feature_schema import FeatureSchema
from src.data.loader import Provenance
from src.data.preprocessing import DataPreprocessor, PreprocessingConfig


SCHEMA = FeatureSchema(
    "1.0", "synthetic", ("length", "protocol"), ("length",), ("protocol",),
    dataset_version="fixture_v1", label_column="outcome", label_mapping={"normal": 0, "other": 1},
    metadata={"mapping_version": "1.0", "dataset": "fixture"},
)
TRAIN = [{"length": n, "protocol": c} for n, c in ((2, "B"), (4, "A"), (10, "B"), (None, None))]


@pytest.mark.parametrize("scaling", ["none", "standard", "min_max"])
def test_train_only_fit_and_reproducible_reload(tmp_path, scaling):
    proc = DataPreprocessor(SCHEMA, PreprocessingConfig(scaling=scaling, unknown_category="ignore"))
    for split in ("validation", "test", "incoming"):
        with pytest.raises(ValueError, match="split='train'"):
            proc.fit(TRAIN, split=split)
    fitted = proc.fit_transform(iter(TRAIN))
    state = proc.to_dict()
    number = state["numeric"]["length"]
    assert number["fill"] == pytest.approx(16 / 3)
    if scaling == "standard":
        assert number["center"] == pytest.approx(16 / 3)
        assert number["scale"] == pytest.approx(np.std([2, 4, 10, 16 / 3]))
    elif scaling == "min_max":
        assert number == {"fill": pytest.approx(16 / 3), "center": 2, "scale": 8}
    assert state["categories"]["protocol"] == [None, "A", "B"]
    assert fitted.feature_names == SCHEMA.feature_names
    assert fitted.feature_mapping_version == "1.0"
    assert fitted.preprocessing_version == 2
    assert state["fit_metadata"]["training_sample_count"] == 4
    assert state["fit_metadata"]["fit_scope"] == "TRAIN_ONLY"
    assert len(state["fit_metadata"]["training_dataset_fingerprint"]) == 64
    assert fitted.statistics["imputed"] == 1

    for value in (1000000, -2000000, 5):
        rows = [{"length": value, "protocol": "unseen"}]
        transformed = proc.transform(rows)
        assert transformed.statistics["unknown_category"] == 1
        assert transformed.matrix[0][0] == (value - number["center"]) / number["scale"]
        assert proc.to_dict() == state
    with pytest.raises(ValueError, match="already fitted"):
        proc.fit(TRAIN)

    path = tmp_path / "state.json"
    proc.save(path)
    reloaded = DataPreprocessor.load(path, expected_schema=SCHEMA)
    assert reloaded.transform(TRAIN) == fitted
    copy_path = tmp_path / "copy.json"
    reloaded.save(copy_path)
    assert path.read_bytes() == copy_path.read_bytes()
    wrong = replace(SCHEMA, metadata={"mapping_version": "2.0"})
    with pytest.raises(ValueError, match="does not match"):
        DataPreprocessor.load(path, expected_schema=wrong)


@pytest.mark.parametrize("case", ["invalid_json", "version", "missing_metadata", "missing_config",
                                  "invalid_scale", "order", "duplicate_json_key", "missing_fingerprint"])
def test_rejects_corrupt_or_incomplete_state(tmp_path, case):
    state = DataPreprocessor(SCHEMA).fit(TRAIN).to_dict()
    path = tmp_path / "bad.json"
    if case == "version":
        state["format_version"] = 99
    elif case == "missing_metadata":
        del state["fit_metadata"]
    elif case == "missing_config":
        del state["config"]["scaling"]
    elif case == "invalid_scale":
        state["numeric"]["length"]["scale"] = 0
    elif case == "order":
        state["feature_names"].reverse()
    elif case == "missing_fingerprint":
        del state["fit_metadata"]["training_dataset_fingerprint"]
    text = json.dumps(state)
    if case == "invalid_json":
        text = "["
    elif case == "duplicate_json_key":
        text = '{"format_version": 2, ' + text[1:]
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        DataPreprocessor.load(path)


def test_legacy_state_load_preserves_transform(tmp_path):
    proc = DataPreprocessor(SCHEMA, PreprocessingConfig(standardize=True)).fit(TRAIN)
    state = proc.to_dict()
    state["format_version"] = 1
    del state["fit_metadata"]
    for field in ("scaling", "invalid_values", "nan_as_missing", "scale_floor"):
        del state["config"][field]
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    loaded = DataPreprocessor.load(path, expected_schema=SCHEMA)
    assert loaded.transform(TRAIN).matrix == proc.transform(TRAIN).matrix
    assert loaded.to_dict()["fit_metadata"]["fit_scope"] == "LEGACY_UNRECORDED"
    with pytest.raises(ValueError, match="Invalid numeric"):
        loaded.transform([{"length": float("nan"), "protocol": "A"}])


@pytest.mark.parametrize("row", [
    {"length": 1},
    {"length": 1, "protocol": "A", "extra": 3},
    {"protocol": "A", "length": 1},
    {"length": 1, "protocol": "A", "outcome": "normal"},
])
def test_rejects_invalid_feature_names(row):
    proc = DataPreprocessor(SCHEMA).fit(TRAIN)
    with pytest.raises(ValueError, match="columns/order"):
        proc.transform([row])


def test_labeled_transform_keeps_raw_labels_codes_and_provenance():
    proc = DataPreprocessor(SCHEMA).fit(TRAIN)
    provenance = Provenance("example.csv", 12, dataset_version="fixture_v1")
    result = proc.transform_records([CleanRecord(TRAIN[0], "normal", provenance)])
    assert result.features.matrix == [[2, 2]]
    assert result.labels == (0,) and result.original_labels == ("normal",)
    assert result.provenance == (provenance,)
    assert result.features.label_mapping == {"normal": 0, "other": 1}
    assert proc.decode_label(1) == "other"
    with pytest.raises(ValueError, match="Missing label"):
        proc.transform_records([CleanRecord(TRAIN[0], None, provenance)])


def test_invalid_inputs_are_visible_when_imputed():
    proc = DataPreprocessor(SCHEMA, PreprocessingConfig(invalid_values="impute")).fit(TRAIN)
    rows = [{"length": value, "protocol": "A"}
            for value in (float("nan"), float("inf"), -float("inf"), "bad", True, None)]
    result = proc.transform(rows)
    assert result.statistics["input_rows"] == result.statistics["output_rows"] == 6
    assert result.statistics["missing"] == 2
    assert result.statistics["nan"] == 1
    assert result.statistics["invalid"] == 4
    assert result.statistics["imputed"] == 6
    assert result.statistics["by_feature"]["invalid"] == {"length": 4}
    assert all(row[0] == pytest.approx(16 / 3) for row in result.matrix)
    strict = DataPreprocessor(SCHEMA, PreprocessingConfig(nan_as_missing=False)).fit(TRAIN)
    for row in rows[:-1]:
        with pytest.raises(ValueError, match="Invalid numeric"):
            strict.transform([row])


@pytest.mark.parametrize("scaling", ["standard", "min_max"])
def test_constant_features_and_near_constant_scale_floor(scaling):
    schema = FeatureSchema("1", "synthetic", ("constant", "near"), ("constant", "near"))
    proc = DataPreprocessor(schema, PreprocessingConfig(scaling=scaling, scale_floor=1e-7))
    proc.fit([{"constant": 5, "near": n} for n in (1.0, 1.000000001)])
    state = proc.to_dict()
    assert state["fit_metadata"]["constant_numeric_features"] == ["constant"]
    assert state["fit_metadata"]["near_constant_numeric_features"] == ["near"]
    assert all(value["scale"] == 1 for value in state["numeric"].values())
    assert proc.transform([{"constant": 5, "near": 1}]).matrix[0][0] == 0


def test_named_numpy_and_dataframe_like_inputs():
    schema = FeatureSchema("1", "synthetic", ("a", "b"), ("a", "b"))
    array = np.array([[1, 3], [2, 4]], dtype=np.float32)
    original = array.copy()
    proc = DataPreprocessor(schema).fit(array, feature_names=("a", "b"))
    assert proc.transform(array, feature_names=("a", "b")).matrix == [[1, 3], [2, 4]]
    assert np.array_equal(array, original)
    with pytest.raises(ValueError, match="requires explicit"):
        proc.transform(array)
    for bad in (array.ravel(), array[:, :1], np.empty((0, 1))):
        with pytest.raises(ValueError, match="two-dimensional"):
            proc.transform(bad, feature_names=("a", "b"))

    class Frame:
        columns = ("a", "b")

        def itertuples(self, *, index, name):
            assert not index and name is None
            return iter([(1, 3), (2, 4)])

    assert proc.transform(Frame()).matrix == [[1, 3], [2, 4]]
    invalid = Frame()
    invalid.columns = ("b", "a")
    with pytest.raises(ValueError, match="order mismatch"):
        proc.transform(invalid)


def test_batch_results_are_invariant_and_streamed():
    proc = DataPreprocessor(SCHEMA).fit(TRAIN)
    row = TRAIN[0]
    reference = proc.transform([row]).matrix[0]
    consumed = 0

    def stream():
        nonlocal consumed
        for _ in range(17000):
            consumed += 1
            yield row

    for size in (17, 1024, 4096):
        consumed = 0
        batches = proc.transform_batches(stream(), size)
        first = next(batches)
        assert consumed == len(first.matrix) == size
        assert first.matrix == [reference] * size
        total = size
        for batch in batches:
            assert batch.matrix == [reference] * batch.statistics["input_rows"]
            total += len(batch.matrix)
        assert total == 17000
    assert proc.transform([]).statistics["output_rows"] == 0
    assert list(proc.transform_batches([])) == []


@pytest.mark.parametrize("size", [0, -1, True, 1.5, "1"])
def test_transform_batches_rejects_invalid_sizes(size):
    proc = DataPreprocessor(SCHEMA).fit(TRAIN)
    with pytest.raises(ValueError, match="positive integer"):
        list(proc.transform_batches(iter(TRAIN), size))


def test_extreme_ood_values_have_no_clipping_or_mutation(tmp_path):
    proc = DataPreprocessor(SCHEMA, PreprocessingConfig(scaling="min_max", unknown_category="ignore")).fit(TRAIN)
    rows = [{"length": value, "protocol": "novel"} for value in (1e308, -1e308)]
    original = [row.copy() for row in rows]
    state = proc.to_dict()
    expected = proc.transform(rows)
    assert expected.feature_names == SCHEMA.feature_names
    assert expected.matrix[0][0] == 1e308 / 8 and expected.matrix[1][0] == -1e308 / 8
    assert expected.statistics["unknown_category"] == 2
    assert expected.statistics["invalid"] == 0
    assert [item.matrix[0] for item in proc.transform_batches(iter(rows), 1)] == expected.matrix
    assert proc.transform([rows[0]]).matrix == expected.matrix[:1]
    path = tmp_path / "ood-state.json"
    proc.save(path)
    assert DataPreprocessor.load(path, expected_schema=SCHEMA).transform(iter(rows)) == expected
    assert proc.to_dict() == state and rows == original


def test_failed_ood_transforms_leave_state_and_later_calls_intact():
    proc = DataPreprocessor(SCHEMA, PreprocessingConfig(scaling="min_max")).fit([
        {"length": 0.0, "protocol": "A"}, {"length": 1e-300, "protocol": "A"},
    ])
    before = proc.to_dict()
    for values, message in [
        ({"length": 1e308, "protocol": "A"}, "Nonfinite transformed"),
        ({"length": 0.0, "protocol": "unseen"}, "Unknown category"),
        ({"length": 0.0, "protocol": 42}, "Invalid categorical"),
    ]:
        stream = proc.transform_batches(iter([{"length": 0.0, "protocol": "A"}, values]), 1)
        assert next(stream).matrix == [[0.0, 1]]
        with pytest.raises(ValueError, match=message):
            next(stream)
        assert proc.to_dict() == before
    assert proc.transform([{"length": 1e-300, "protocol": "A"}]).matrix == [[1.0, 1]]


@pytest.mark.parametrize(("label", "message"), [("   ", "Missing label"), ("unknown", "Unknown value")])
def test_bad_labels_do_not_return_labeled_results(label, message):
    proc = DataPreprocessor(SCHEMA).fit(TRAIN)
    state = proc.to_dict()
    with pytest.raises(ValueError, match=message):
        proc.transform_records([CleanRecord(TRAIN[0], label, Provenance("fixture.csv", 2))])
    assert proc.to_dict() == state


def test_preprocessing_state_bad_category_dictionary_is_rejected_and_released(tmp_path):
    proc = DataPreprocessor(SCHEMA).fit(TRAIN)
    state = proc.to_dict()
    state["categories"]["protocol"] = [None, "A", "A"]
    path = tmp_path / "malformed-state.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(ValueError, match="category mapping"):
        DataPreprocessor.load(path)
    path.unlink()
    proc.save(path)
    assert DataPreprocessor.load(path).transform(TRAIN) == proc.transform(TRAIN)
