from dataclasses import replace

import pytest

from src.data.cleaning import CleaningConfig, clean_batch
from src.data.feature_schema import FeatureSchema
from src.data.loader import iter_csv_batches
from src.data.preprocessing import DataPreprocessor, PreprocessingConfig


SCHEMA = FeatureSchema("1", "synthetic", ("n", "cat"), ("n",), ("cat",))


@pytest.mark.parametrize("strategy", ["mean", "median"])
def test_validation_and_test_cannot_change_train_statistics(strategy, tmp_path):
    config = PreprocessingConfig(numeric_missing=strategy, standardize=True,
                                 categorical_encoding="one_hot", unknown_category="ignore")
    processor = DataPreprocessor(SCHEMA, config).fit([{"n": 1, "cat": "B"}, {"n": 3, "cat": "A"}])
    before = processor.to_dict()
    assert before["numeric"]["n"] == {"fill": 2, "center": 2, "scale": 1}
    assert before["categories"]["cat"] == [None, "A", "B"]
    validation = processor.transform([{"n": 1000, "cat": "validation-only"}])
    test = processor.transform([{"n": -1000, "cat": None}, {"n": None, "cat": "A"}])
    assert validation.matrix == [[998, 0, 0, 0]]
    assert test.matrix == [[-1002, 1, 0, 0], [0, 0, 1, 0]]
    assert validation.feature_names == test.feature_names == ("n", "cat=null", 'cat="A"', 'cat="B"')
    assert processor.to_dict() == before
    with pytest.raises(ValueError, match="already fitted"):
        processor.fit([{"n": 1000, "cat": "test"}])
    path = tmp_path / "state.json"
    processor.save(path)
    assert DataPreprocessor.load(path, expected_schema=SCHEMA).transform(
        [{"n": 1000, "cat": "validation-only"}]
    ) == validation
    with pytest.raises(ValueError, match="does not match"):
        DataPreprocessor.load(path, expected_schema=replace(SCHEMA, schema_version="2"))


@pytest.mark.parametrize(("strategy", "expected"), [("mean", 5), ("median", 3), ("constant", -5)])
def test_missing_imputation_strategies(strategy, expected):
    config = PreprocessingConfig(numeric_missing=strategy, numeric_constant=-5)
    fitted = DataPreprocessor(SCHEMA, config).fit([{"n": n, "cat": "known"} for n in (1, 3, 11)])
    assert fitted.transform([{"n": None, "cat": "known"}]).matrix == [[expected, 1]]


def test_invalid_and_empty_inputs():
    processor = DataPreprocessor(SCHEMA)
    with pytest.raises(ValueError, match="Fit on Train"):
        processor.transform([])
    with pytest.raises(ValueError, match="empty"):
        processor.fit([])
    with pytest.raises(ValueError, match="Invalid numeric"):
        processor.fit([{"n": float("inf"), "cat": "x"}])
    processor.fit([{"n": 1, "cat": "x"}])
    assert processor.transform([]).matrix == []
    with pytest.raises(ValueError, match="order mismatch"):
        processor.transform([{"n": 1}])
    with pytest.raises(ValueError, match="Unknown category"):
        processor.transform([{"n": 1, "cat": "y"}])


def test_synthetic_csv_to_matrix(tmp_path):
    schema = replace(SCHEMA, label_column="outcome", input_columns=(),
                     label_mapping={"Tốt": 0, "Khác": 1})
    path = tmp_path / "fixture.csv"
    path.write_text("n,cat,outcome\n1, x ,Tốt\n3,,Khác\n", encoding="utf-8")
    raw = next(iter_csv_batches(path, schema))
    cleaned, report = clean_batch(raw, CleaningConfig(schema, strip_categories=True))
    assert report["missing_count"] == 1
    X = [record.features for record in cleaned]
    y = [schema.encode_label(record.label) for record in cleaned]
    assert y == [0, 1]
    assert DataPreprocessor(schema).fit(X).transform(X).matrix == [[1, 1], [3, 0]]
