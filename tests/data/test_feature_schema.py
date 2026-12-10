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


@pytest.mark.parametrize(("changes", "message"), [
    ({"feature_names": (), "numeric_features": (), "categorical_features": ()}, "required"),
    ({"feature_names": ("n", " "), "categorical_features": (" ",)}, "nonblank"),
    ({"feature_names": ("n", "n"), "categorical_features": ("n",)}, "unique"),
    ({"label_column": "n"}, "unique"),
    ({"categorical_features": ("n",)}, "exactly one"),
    ({"input_columns": ("n", "target")}, "include every"),
    ({"label_mapping": {"a": 0, "b": 0}}, "unique nonnegative"),
    ({"label_mapping": {"a": -1}}, "unique nonnegative"),
    ({"schema_version": 2}, "version"),
    ({"feature_names": "nc", "numeric_features": ("n",), "categorical_features": ("c",)}, "sequence"),
])
def test_schema_rejects_invalid_declarations(changes, message):
    schema = FeatureSchema("1", "synthetic", ("n", "c"), ("n",), ("c",), label_column="target")
    with pytest.raises(ValueError, match=message):
        replace(schema, **{"input_columns": (), **changes})


@pytest.mark.parametrize("content", [
    "{",
    "[]",
    '{"schema_version":"1","dataset_source":"synthetic"}',
    '{"schema_version":"1","schema_version":"2","dataset_source":"synthetic","feature_names":["n"],"numeric_features":["n"]}',
    '{"schema_version":"1","dataset_source":"synthetic","feature_names":["n"],"numeric_features":["n"],"excluded_columns":""}',
    '{"schema_version":"1","dataset_source":"synthetic","feature_names":["n"],"numeric_features":["n"],"metadata":[]}',
])
def test_schema_rejects_invalid_json_and_missing_fields(tmp_path, content):
    path = tmp_path / "schema.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        FeatureSchema.load(path)


def test_schema_load_can_require_version_without_reordering(tmp_path):
    schema = FeatureSchema("1", "synthetic", ("b", "a"), ("a", "b"))
    path = tmp_path / "schema.json"
    schema.save(path)
    assert FeatureSchema.load(path, expected_version="1").feature_names == ("b", "a")
    with pytest.raises(ValueError, match="version"):
        FeatureSchema.load(path, expected_version="2")
