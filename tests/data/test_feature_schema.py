from dataclasses import replace

import pytest

from src.data.feature_schema import ExcludedColumn, FeatureSchema


def test_schema_label_order_and_roundtrip(tmp_path):
    schema = FeatureSchema("fixture-v2", "synthetic", ("n", "cat"), ("n",), ("cat",),
                           label_column="target", label_mapping={"Tốt": 0, "Khác": 1},
                           excluded_columns=(ExcludedColumn("id", "identifier", "privacy"),),
                           input_columns=("id", "n", "target", "cat"))
    path = tmp_path / "schema.json"
    schema.save(path)
    restored = FeatureSchema.load(path)
    assert restored == schema
    assert not restored.verified
    assert replace(restored, schema_version="fixture-v3") != restored
    features, label = restored.split_record({"id": "dev", "n": "4", "target": "Khác", "cat": "x"})
    assert tuple(features) == ("n", "cat")
    assert label == 1
    with pytest.raises(ValueError, match="Unknown value"):
        restored.encode_label("unknown")
    with pytest.raises(ValueError, match="unverified"):
        replace(restored, verified=True)


@pytest.mark.parametrize(("columns", "error"), [
    (("n",), "Missing"),
    (("n", "cat", "extra"), "unexpected"),
    (("cat", "n"), "order"),
    (("n", "n"), "duplicate"),
])
def test_invalid_columns(columns, error):
    schema = FeatureSchema("1", "synthetic", ("n", "cat"), ("n",), ("cat",))
    with pytest.raises(ValueError, match=error):
        schema.validate_columns(columns)
