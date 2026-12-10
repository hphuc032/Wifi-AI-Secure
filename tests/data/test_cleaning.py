import pytest

from src.data.cleaning import CleaningConfig, clean_batch
from src.data.feature_schema import ExcludedColumn, FeatureSchema
from src.data.loader import CsvRecord, Provenance


SCHEMA = FeatureSchema("1", "synthetic", ("n", "cat"), ("n",), ("cat",),
                       label_column="target", excluded_columns=(ExcludedColumn("drop", "fixture", "test"),))


def record(n, cat, index=2):
    return CsvRecord({"n": n, "cat": cat, "drop": "raw", "target": " Tốt "},
                     Provenance("fixture.csv", index))


def test_clean_missing_invalid_duplicates_and_source():
    records = [record(n, " x ", i + 2) for i, n in enumerate(
        ["", " ", "NaN", "NULL", "NA", "N/A", "?", "inf", "-Inf", "bad", "2", "2"]
    )]
    original = [row.values.copy() for row in records]
    clean, report = clean_batch(records, CleaningConfig(SCHEMA, ("?",), True))
    assert report["missing_count"] == 7
    assert report["invalid_numeric_count"] == 3
    assert report["duplicate_count"] == 1
    assert report["rows_input"] == report["rows_output"] == 12
    assert report["columns_excluded"][0]["reason"] == "fixture"
    assert clean[-1].features == {"n": 2.0, "cat": "x"}
    assert clean[-1].label == " Tốt "
    assert [row.values for row in records] == original
    assert report["quality_flags"]["cat"]["constant"]
    assert report["quality_flags"]["n"]["high_missing"]


def test_explicit_duplicate_and_invalid_policies():
    records = [record("1", "a"), record("1", "a")]
    assert clean_batch(records, CleaningConfig(SCHEMA, duplicates="drop"))[1]["rows_output"] == 1
    with pytest.raises(ValueError, match="duplicate"):
        clean_batch(records, CleaningConfig(SCHEMA, duplicates="error"))
    with pytest.raises(ValueError, match="fixture.csv:2: invalid numeric"):
        clean_batch([record("bad", "a")], CleaningConfig(SCHEMA, invalid_numeric="error"))


def test_quality_flags():
    records = [record("1" if i < 99 else "2", str(i)) for i in range(100)]
    _, report = clean_batch(records, CleaningConfig(SCHEMA))
    assert report["quality_flags"]["n"]["near_constant"]
    assert report["quality_flags"]["cat"]["high_cardinality"]


@pytest.mark.parametrize(("value", "expected", "invalid"), [
    ("1.79e308", 1.79e308, 0), ("1.80e308", None, 1), ("-1e500", None, 1),
    ("true", None, 1), ("False", None, 1), ("001", 1.0, 0),
])
def test_numeric_boundaries_do_not_coerce_boolean_tokens(value, expected, invalid):
    raw = record(value, "never-seen")
    clean, report = clean_batch([raw], CleaningConfig(SCHEMA))
    assert clean[0].features == {"n": expected, "cat": "never-seen"}
    assert clean[0].provenance is raw.provenance
    assert raw.values["n"] == value
    assert report["invalid_numeric_count"] == invalid


@pytest.mark.parametrize("value", [None, True, [], {"other": "value"}])
def test_invalid_raw_value_types_have_context(value):
    raw = record(value, "cat", 25)
    with pytest.raises(ValueError, match=r"^fixture\.csv:25: expected text in column 'n'"):
        clean_batch([raw], CleaningConfig(SCHEMA))


def test_empty_batch_and_missing_label_stay_explicit():
    clean, report = clean_batch(iter(()), CleaningConfig(SCHEMA))
    assert clean == []
    assert report["rows_input"] == report["rows_output"] == report["missing_count"] == 0
    raw = record("1", "a")
    raw.values["target"] = " "
    clean, _ = clean_batch([raw], CleaningConfig(SCHEMA))
    assert clean[0].label == " " and "target" not in clean[0].features
    del raw.values["target"]
    with pytest.raises(ValueError, match=r"^fixture\.csv:2: Missing"):
        clean_batch([raw], CleaningConfig(SCHEMA))


def test_rows_with_distinct_raw_labels_do_not_count_as_duplicates():
    rows = [record("1", "a"), record("1", "a")]
    rows[1].values["target"] = "Khác"
    clean, report = clean_batch(rows, CleaningConfig(SCHEMA, duplicates="drop"))
    assert [item.label for item in clean] == [" Tốt ", "Khác"]
    assert report["duplicate_count"] == 0
