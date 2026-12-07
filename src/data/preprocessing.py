"""Train-fitted tabular transformations with JSON-only persistence."""

import json
import math
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path

from .feature_schema import FeatureSchema


@dataclass(frozen=True)
class PreprocessingConfig:
    numeric_missing: str = "mean"
    numeric_constant: float = 0.0
    standardize: bool = False
    categorical_encoding: str = "ordinal"
    unknown_category: str = "error"

    def __post_init__(self):
        if self.numeric_missing not in {"mean", "median", "constant"}:
            raise ValueError("numeric_missing must be mean, median or constant")
        if not math.isfinite(self.numeric_constant):
            raise ValueError("numeric_constant must be finite")
        if self.categorical_encoding not in {"ordinal", "one_hot"}:
            raise ValueError("categorical_encoding must be ordinal or one_hot")
        if self.unknown_category not in {"error", "ignore"}:
            raise ValueError("unknown_category must be error or ignore")


@dataclass(frozen=True)
class TransformResult:
    matrix: list[list[float]]
    feature_names: tuple[str, ...]
    metadata: dict


class NumericSummary:
    """Online population moments, with exact median storage only when requested."""

    def __init__(self, retain_values):
        self.count = 0
        self.mean = 0.0
        self.m2 = 0.0
        self.values = [] if retain_values else None

    def add(self, value):
        self.count += 1
        delta = value - self.mean
        self.mean += delta / self.count
        self.m2 += delta * (value - self.mean)
        if self.values is not None:
            self.values.append(value)

    def scaling(self, fill, total):
        missing = total - self.count
        if not self.count:
            return fill, 1.0
        if not missing:
            return self.mean, math.sqrt(self.m2 / total) or 1.0
        delta = fill - self.mean
        center = self.mean + delta * (missing / total)
        m2 = self.m2 + delta * delta * (self.count / total) * missing
        return center, math.sqrt(m2 / total) or 1.0


class DataPreprocessor:
    """Fit once on Train, then transform ordered feature mappings independently."""

    def __init__(self, schema: FeatureSchema, config=PreprocessingConfig()):
        self.schema = schema
        self.config = config
        self._state = None

    def _validate_row(self, row):
        if tuple(row) != self.schema.feature_names:
            raise ValueError(f"Feature columns/order mismatch: expected {self.schema.feature_names!r}, "
                             f"got {tuple(row)!r}")
        for name in self.schema.numeric_features:
            value = row[name]
            if value is not None and (type(value) not in {int, float} or not math.isfinite(value)):
                raise ValueError(f"Invalid numeric feature {name!r}")
        for name in self.schema.categorical_features:
            if row[name] is not None and not isinstance(row[name], str):
                raise ValueError(f"Invalid categorical feature {name!r}")

    def fit(self, X_train):
        if self._state is not None:
            raise ValueError("Preprocessor already fitted; transform Validation/Test with the Train state")
        strategy = self.config.numeric_missing
        numbers = {name: NumericSummary(strategy == "median")
                   for name in self.schema.numeric_features}
        categories = {name: set() for name in self.schema.categorical_features}
        row_count = 0
        for row in X_train:
            self._validate_row(row)
            row_count += 1
            for name, summary in numbers.items():
                if row[name] is not None:
                    summary.add(float(row[name]))
            for name, values in categories.items():
                if row[name] is not None:
                    values.add(row[name])
        if not row_count:
            raise ValueError("Training input is empty")

        numeric = {}
        for name, summary in numbers.items():
            if strategy == "constant":
                fill = self.config.numeric_constant
            elif not summary.count:
                raise ValueError(f"No observed Train values for {name!r}; use constant imputation")
            else:
                fill = summary.mean if strategy == "mean" else statistics.median(summary.values)
            center, scale = summary.scaling(fill, row_count) if self.config.standardize else (0.0, 1.0)
            if not all(math.isfinite(value) for value in (fill, center, scale)):
                raise ValueError(f"Nonfinite fitted statistics for {name!r}")
            numeric[name] = {"fill": fill, "center": center, "scale": scale}
        categorical = {name: [None, *sorted(values)] for name, values in categories.items()}
        self._set_state(numeric, categorical)
        return self

    def _set_state(self, numeric, categorical):
        names = []
        mappings = {}
        for name in self.schema.feature_names:
            if name in numeric or self.config.categorical_encoding == "ordinal":
                names.append(name)
            else:
                names.extend(f"{name}={json.dumps(value, ensure_ascii=False)}"
                             for value in categorical[name])
            if name in categorical:
                mappings[name] = {value: index for index, value in enumerate(categorical[name])}
        if len(names) != len(set(names)):
            raise ValueError("Encoded output feature names collide")
        self._state = (numeric, categorical, mappings, tuple(names))

    def transform(self, rows):
        if self._state is None:
            raise ValueError("Fit on Train before transform")
        numeric, categorical, mappings, names = self._state
        matrix = []
        for row in rows:
            self._validate_row(row)
            output = []
            for name in self.schema.feature_names:
                value = row[name]
                if name in numeric:
                    stats = numeric[name]
                    filled = stats["fill"] if value is None else value
                    transformed = (filled - stats["center"]) / stats["scale"]
                    if not math.isfinite(transformed):
                        raise ValueError(f"Nonfinite transformed feature {name!r}")
                    output.append(float(transformed))
                else:
                    code = mappings[name].get(value, -1)
                    if code < 0 and self.config.unknown_category == "error":
                        raise ValueError(f"Unknown category in feature {name!r}")
                    if self.config.categorical_encoding == "ordinal":
                        output.append(float(code))
                    else:
                        output.extend(float(index == code) for index in range(len(categorical[name])))
            matrix.append(output)
        return TransformResult(matrix, names, self.to_dict())

    def to_dict(self):
        if self._state is None:
            raise ValueError("No fitted state")
        numeric, categorical, _, names = self._state
        return {
            "format_version": 1,
            "schema": self.schema.to_dict(),
            "config": asdict(self.config),
            "numeric": {name: dict(stats) for name, stats in numeric.items()},
            "categories": {name: list(values) for name, values in categorical.items()},
            "feature_names": list(names),
        }

    def save(self, path):
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2,
                                         allow_nan=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path, *, expected_schema=None):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data["format_version"] != 1:
            raise ValueError("Unsupported preprocessing format version")
        schema = FeatureSchema.from_dict(data["schema"])
        if expected_schema is not None and schema != expected_schema:
            raise ValueError("Saved schema does not match expected schema")
        processor = cls(schema, PreprocessingConfig(**data["config"]))
        numeric, categories = data["numeric"], data["categories"]
        if set(numeric) != set(schema.numeric_features) or set(categories) != set(schema.categorical_features):
            raise ValueError("Fitted state does not match feature schema")
        for stats in numeric.values():
            if (set(stats) != {"fill", "center", "scale"} or
                    any(type(value) not in {int, float} or not math.isfinite(value) for value in stats.values()) or
                    stats["scale"] <= 0):
                raise ValueError("Invalid fitted numeric state")
        for values in categories.values():
            if (not isinstance(values, list) or not values or values[0] is not None or
                    any(not isinstance(value, str) for value in values[1:]) or
                    values[1:] != sorted(set(values[1:]))):
                raise ValueError("Invalid fitted category mapping")
        processor._set_state(numeric, categories)
        if tuple(data["feature_names"]) != processor._state[3]:
            raise ValueError("Saved output feature order does not match fitted state")
        return processor
