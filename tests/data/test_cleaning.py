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
