"""Versioned, explicitly ordered schema for CSV validation and label separation."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ExcludedColumn:
    name: str
    reason: str
    category: str
    provisional: bool = True


@dataclass(frozen=True)
class FeatureSchema:
    schema_version: str
    dataset_source: str
    feature_names: tuple[str, ...]
    numeric_features: tuple[str, ...] = ()
    categorical_features: tuple[str, ...] = ()
    dataset_version: str | None = None
    label_column: str | None = None
    excluded_columns: tuple[ExcludedColumn, ...] = ()
    input_columns: tuple[str, ...] = ()
    label_mapping: dict[str, int] = field(default_factory=dict)
    verified: bool = False
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        for name in ("feature_names", "numeric_features", "categorical_features",
                     "excluded_columns", "input_columns"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        object.__setattr__(self, "label_mapping", dict(self.label_mapping))
        if not self.schema_version.strip() or not self.dataset_source.strip() or not self.feature_names:
            raise ValueError("Schema version, dataset source and features are required")
        typed = self.numeric_features + self.categorical_features
        if len(typed) != len(self.feature_names) or set(typed) != set(self.feature_names):
            raise ValueError("Each feature must have exactly one numeric or categorical type")
        expected = self.feature_names + tuple(col.name for col in self.excluded_columns)
        if self.label_column is not None:
            expected += (self.label_column,)
        if any(not name.strip() for name in expected) or len(set(expected)) != len(expected):
            raise ValueError("Schema column names must be nonblank and unique")
        if any(not col.reason.strip() or not col.category.strip() for col in self.excluded_columns):
            raise ValueError("Excluded columns require a reason and category")
        if self.input_columns:
            if len(self.input_columns) != len(expected) or set(self.input_columns) != set(expected):
                raise ValueError("input_columns must include every declared column exactly once")
            if tuple(col for col in self.input_columns if col in self.feature_names) != self.feature_names:
                raise ValueError("input_columns must preserve feature order")
        else:
            object.__setattr__(self, "input_columns", expected)
        codes = tuple(self.label_mapping.values())
        if self.label_mapping and (self.label_column is None or
                                   any(type(code) is not int or code < 0 for code in codes) or
                                   len(set(codes)) != len(codes)):
            raise ValueError("Label mapping requires a label column and unique nonnegative integer codes")
        if type(self.verified) is not bool:
            raise ValueError("verified must be boolean")
        if self.verified and self.dataset_source.casefold().startswith("synthetic"):
            raise ValueError("Synthetic schemas must remain unverified")

    def validate_columns(self, columns):
        actual = tuple(columns)
        if actual == self.input_columns:
            return
        if any(not col.strip() for col in actual) or len(set(actual)) != len(actual):
            raise ValueError(f"Blank or duplicate columns: {actual!r}")
        missing = [col for col in self.input_columns if col not in actual]
        extra = [col for col in actual if col not in self.input_columns]
        if missing or extra:
            raise ValueError(f"Missing columns: {missing}; unexpected columns: {extra}")
        if actual != self.input_columns:
            raise ValueError(f"Column order mismatch: expected {self.input_columns!r}, got {actual!r}")

    def split_record(self, values):
        """Return ordered features and the mapped label, or the raw label without a mapping."""
        self.validate_columns(values)
        features = {col: values[col] for col in self.feature_names}
        if self.label_column is None:
            return features, None
        return features, self.encode_label(values[self.label_column])

    def encode_label(self, label):
        if self.label_mapping:
            if label not in self.label_mapping:
                raise ValueError(f"Unknown value for label column {self.label_column!r}")
            label = self.label_mapping[label]
        return label

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        fields = dict(data)
        fields["excluded_columns"] = tuple(
            ExcludedColumn(**col) for col in fields.get("excluded_columns", ())
        )
        return cls(**fields)

    def save(self, path):
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2,
                                         allow_nan=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
