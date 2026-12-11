"""Train-fitted tabular transformations with JSON-only persistence."""

import hashlib
import json
import math
import statistics
from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from itertools import islice, tee
from numbers import Real
from pathlib import Path

from .feature_schema import FeatureSchema

STATE_VERSION = 2
_FINGERPRINT_METHOD = "SHA-256 over ordered names and normalized feature rows as UTF-8 JSON lines"


@dataclass(frozen=True)
class PreprocessingConfig:
    numeric_missing: str = "mean"
    numeric_constant: float = 0.0
    standardize: bool = False
    categorical_encoding: str = "ordinal"
    unknown_category: str = "error"
    scaling: str = "none"
    invalid_values: str = "error"
    nan_as_missing: bool = True
    scale_floor: float = 0.0

    def __post_init__(self):
        if self.numeric_missing not in {"mean", "median", "constant"}:
            raise ValueError("numeric_missing must be mean, median or constant")
        if type(self.numeric_constant) not in {int, float} or not math.isfinite(self.numeric_constant):
            raise ValueError("numeric_constant must be finite")
        if self.categorical_encoding not in {"ordinal", "one_hot"}:
            raise ValueError("categorical_encoding must be ordinal or one_hot")
        if self.unknown_category not in {"error", "ignore"}:
            raise ValueError("unknown_category must be error or ignore")
        if self.scaling not in {"none", "standard", "min_max"}:
            raise ValueError("scaling must be none, standard or min_max")
        if type(self.standardize) is not bool or (self.standardize and self.scaling == "min_max"):
            raise ValueError("standardize must be boolean and cannot be combined with min_max")
        if self.invalid_values not in {"error", "impute"}:
            raise ValueError("invalid_values must be error or impute")
        if type(self.nan_as_missing) is not bool:
            raise ValueError("nan_as_missing must be boolean")
        if (type(self.scale_floor) not in {int, float}
                or not math.isfinite(self.scale_floor) or self.scale_floor < 0):
            raise ValueError("scale_floor must be finite and nonnegative")

    @property
    def scaling_method(self):
        return "standard" if self.standardize else self.scaling


@dataclass(frozen=True)
class TransformResult:
    matrix: list[list[float]]
    feature_names: tuple[str, ...]
    metadata: dict
    statistics: dict = field(default_factory=dict)

    @property
    def label_mapping(self):
        return dict(self.metadata["schema"]["label_mapping"])

    @property
    def preprocessing_version(self):
        return self.metadata["format_version"]

    @property
    def feature_mapping_version(self):
        return self.metadata["schema"]["metadata"].get("mapping_version")

    @property
    def feature_schema_version(self):
        return self.metadata["schema"]["schema_version"]


@dataclass(frozen=True)
class LabeledTransformResult:
    features: TransformResult
    labels: tuple
    provenance: tuple
    original_labels: tuple = ()


class RowTransformError(ValueError):
    """A transformation failure with its one-based position in the input batch."""

    def __init__(self, row_number, reason):
        self.row_number = row_number
        super().__init__(f"Row {row_number}: {reason}")


class NumericSummary:
    """Online population moments, with exact median storage only when requested."""

    def __init__(self, retain_values):
        self.count = 0
        self.mean = 0.0
        self.m2 = 0.0
        self.minimum = math.inf
        self.maximum = -math.inf
        self.values = [] if retain_values else None

    def add(self, value):
        self.count += 1
        delta = value - self.mean
        self.mean += delta / self.count
        self.m2 += delta * (value - self.mean)
        self.minimum = min(self.minimum, value)
        self.maximum = max(self.maximum, value)
        if self.values is not None:
            self.values.append(value)

    def scaling(self, fill, total):
        missing = total - self.count
        if not self.count:
            return fill, 0.0
        if not missing:
            return self.mean, math.sqrt(self.m2 / total)
        delta = fill - self.mean
        center = self.mean + delta * (missing / total)
        m2 = self.m2 + delta * delta * (self.count / total) * missing
        return center, math.sqrt(m2 / total)


def _check_names(actual, expected):
    if actual != expected:
        raise ValueError(f"Feature columns/order mismatch: expected {expected!r}")


def _rows(data, expected, feature_names):
    """Adapt ordered mappings, named matrices and DataFrame-like row iterators."""
    if isinstance(feature_names, (str, bytes, Mapping)):
        raise ValueError("feature_names must be an ordered sequence of column names")
    names = tuple(feature_names) if feature_names is not None else None
    if hasattr(data, "columns") and callable(getattr(data, "itertuples", None)):
        _check_names(tuple(data.columns), expected)
        data = data.itertuples(index=False, name=None)
        names = expected if names is None else names
    elif hasattr(data, "ndim"):
        if names is None:
            raise ValueError("Matrix input requires explicit feature_names")
        if data.ndim != 2 or data.shape[1] != len(expected):
            raise ValueError("Expected a two-dimensional matrix with schema feature count")
    if names is not None:
        _check_names(names, expected)
    if isinstance(data, (Mapping, str, bytes)):
        raise ValueError("Expected a row iterable, matrix or DataFrame")
    try:
        iterator = iter(data)
    except TypeError as error:
        raise ValueError("Expected a row iterable, matrix or DataFrame") from error
    for row in iterator:
        if isinstance(row, Mapping):
            _check_names(tuple(row), expected)
            yield row
        else:
            if names is None or isinstance(row, (str, bytes)):
                raise ValueError("Expected an ordered feature mapping or a named matrix row")
            try:
                yield dict(zip(names, row, strict=True))
            except (TypeError, ValueError) as error:
                raise ValueError("Matrix row width does not match feature count") from error


def _new_counts():
    return {key: Counter() for key in ("missing", "nan", "invalid", "imputed", "unknown_category")}


def _median(values):
    middle = statistics.median(values)
    if math.isfinite(middle):
        return middle
    # An overflowing sum of two finite central values has operands of the same sign.
    ordered = sorted(values)
    upper = len(ordered) // 2
    left, right = ordered[upper - 1:upper + 1]
    return left + (right - left) / 2


def _quality(counts, input_rows, output_rows, feature_names):
    return {
        "input_rows": input_rows,
        "output_rows": output_rows,
        "features_transformed": list(feature_names),
        "features_rejected": [],
        **{key: sum(value.values()) for key, value in counts.items()},
        "by_feature": {key: dict(value) for key, value in counts.items()},
    }


def _unique_json_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate key in preprocessing JSON")
    return result


def _invalid_json_constant(value):
    raise ValueError(f"Nonfinite value in preprocessing JSON: {value}")


def _validate_fit_metadata(metadata, numeric_features):
    if not isinstance(metadata, dict) or set(metadata) != {
        "fit_scope", "training_sample_count", "training_dataset_fingerprint", "fingerprint_method",
        "constant_numeric_features", "near_constant_numeric_features", "quality",
    }:
        raise ValueError("Incomplete fit metadata")
    scope = metadata["fit_scope"]
    count = metadata["training_sample_count"]
    digest = metadata["training_dataset_fingerprint"]
    method = metadata["fingerprint_method"]
    quality = metadata["quality"]
    if scope == "LEGACY_UNRECORDED":
        if any(value is not None for value in (count, digest, method, quality)):
            raise ValueError("Invalid legacy fit metadata")
    elif (scope not in ("TRAIN_ONLY", "EXPERIMENTAL") or type(count) is not int or count < 1
          or not isinstance(digest, str) or len(digest) != 64
          or any(character not in "0123456789abcdef" for character in digest)
          or method != _FINGERPRINT_METHOD or not isinstance(quality, dict)
          or quality.get("input_rows") != count or quality.get("output_rows") != count):
        raise ValueError("Invalid fit metadata")
    for key in ("constant_numeric_features", "near_constant_numeric_features"):
        features = metadata[key]
        if (not isinstance(features, list) or any(not isinstance(name, str) or name not in numeric_features
                                                 for name in features)
                or len(set(features)) != len(features)):
            raise ValueError("Invalid fit feature diagnostics")


class DataPreprocessor:
    """Fit once on Train, then transform ordered feature mappings independently."""

    def __init__(self, schema: FeatureSchema, config=PreprocessingConfig()):
        self.schema = schema
        self.config = config
        self._state = None
        self._fit_metadata = None

    def _value(self, name, value, numeric, counts):
        if value is None:
            counts["missing"][name] += 1
            return None
        number = None
        if isinstance(value, Real) and not isinstance(value, bool):
            try:
                number = float(value)
            except OverflowError:
                pass
        if number is not None and math.isnan(number):
            counts["nan"][name] += 1
            if self.config.nan_as_missing:
                counts["missing"][name] += 1
                return None
        if numeric and number is not None and math.isfinite(number):
            return number
        if not numeric and isinstance(value, str):
            return str(value)
        kind = "numeric" if numeric else "categorical"
        if self.config.invalid_values == "error":
            raise ValueError(f"Invalid {kind} feature {name!r}")
        counts["invalid"][name] += 1
        return None

    def fit(self, X_train, *, feature_names=None, split="train", fit_scope="TRAIN_ONLY"):
        """Fit on caller-supplied Train rows or a specifically marked experimental sample."""
        if self._state is not None:
            raise ValueError("Preprocessor already fitted; transform Validation/Test with the Train state")
        if split != "train":
            raise ValueError("Fitting requires split='train'")
        if fit_scope not in {"TRAIN_ONLY", "EXPERIMENTAL"}:
            raise ValueError("fit_scope must be TRAIN_ONLY or EXPERIMENTAL")
        strategy = self.config.numeric_missing
        numbers = {name: NumericSummary(strategy == "median")
                   for name in self.schema.numeric_features}
        categories = {name: set() for name in self.schema.categorical_features}
        counts = _new_counts()
        names = self.schema.feature_names
        fingerprint = hashlib.sha256(json.dumps(names, ensure_ascii=False).encode("utf-8") + b"\n")
        row_count = 0
        for row in _rows(X_train, names, feature_names):
            row_count += 1
            clean = {name: self._value(name, row[name], name in numbers, counts) for name in names}
            fingerprint.update(json.dumps(list(clean.values()), ensure_ascii=False,
                                          allow_nan=False).encode("utf-8") + b"\n")
            for name, summary in numbers.items():
                if clean[name] is not None:
                    summary.add(clean[name])
            for name, values in categories.items():
                if clean[name] is not None:
                    values.add(clean[name])
        if not row_count:
            raise ValueError("Training input is empty")

        numeric = {}
        constant_features = []
        near_constant_features = []
        scaling = self.config.scaling_method
        for name, summary in numbers.items():
            if strategy == "constant":
                fill = self.config.numeric_constant
            elif not summary.count:
                raise ValueError(f"No observed Train values for {name!r}; use constant imputation")
            else:
                fill = summary.mean if strategy == "mean" else _median(summary.values)
            minimum = summary.minimum
            maximum = summary.maximum
            if summary.count < row_count:
                minimum, maximum = min(minimum, fill), max(maximum, fill)
                counts["imputed"][name] = row_count - summary.count
            spread = maximum - minimum
            if spread == 0:
                constant_features.append(name)
            elif spread <= self.config.scale_floor:
                near_constant_features.append(name)
            if scaling == "standard":
                center, scale = summary.scaling(fill, row_count)
            elif scaling == "min_max":
                center, scale = minimum, spread
            else:
                center, scale = 0.0, 1.0
            if not all(math.isfinite(value) for value in (fill, center, scale)):
                raise ValueError(f"Nonfinite fitted statistics for {name!r}")
            if scaling != "none" and scale <= self.config.scale_floor:
                scale = 1.0
            numeric[name] = {"fill": fill, "center": center, "scale": scale}
        categorical = {name: [None, *sorted(values)] for name, values in categories.items()}
        self._set_state(numeric, categorical)
        self._fit_metadata = {
            "fit_scope": fit_scope,
            "training_sample_count": row_count,
            "training_dataset_fingerprint": fingerprint.hexdigest(),
            "fingerprint_method": _FINGERPRINT_METHOD,
            "constant_numeric_features": constant_features,
            "near_constant_numeric_features": near_constant_features,
            "quality": _quality(counts, row_count, row_count, names),
        }
        return self

    def fit_transform(self, X_train, *, feature_names=None, split="train", fit_scope="TRAIN_ONLY"):
        """Fit and transform one input, buffering rows to support one-shot iterators."""
        train, replay = tee(_rows(X_train, self.schema.feature_names, feature_names))
        return self.fit(train, split=split, fit_scope=fit_scope).transform(replay)

    def transform_records(self, records):
        """Transform cleaned records, retaining labels and provenance in row order."""
        if isinstance(records, (TransformResult, LabeledTransformResult)):
            raise ValueError("Expected raw records, received already-transformed data")
        records = tuple(records)
        labels = tuple(record.label for record in records)
        if self.schema.label_column and any(
            label is None or isinstance(label, str) and not label.strip() for label in labels
        ):
            raise ValueError(f"Missing label for {self.schema.label_column!r}")
        return LabeledTransformResult(
            self.transform(record.features for record in records),
            tuple(self.schema.encode_label(label) for label in labels),
            tuple(record.provenance for record in records),
            labels,
        )

    def decode_label(self, code):
        """Return the original schema label for an encoded prediction."""
        if not self.schema.label_mapping:
            return code
        for label, encoded in self.schema.label_mapping.items():
            if code == encoded:
                return label
        raise ValueError(f"Unknown encoded label {code!r}")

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

    def transform(self, rows, *, feature_names=None):
        if self._state is None:
            raise ValueError("Fit on Train before transform")
        return self._transform(_rows(rows, self.schema.feature_names, feature_names))

    def transform_batches(self, rows, batch_size=4096, *, feature_names=None):
        """Yield bounded batches using the same fitted parameters and output ordering."""
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError("batch_size must be a positive integer")
        if self._state is None:
            raise ValueError("Fit on Train before transform")
        rows = _rows(rows, self.schema.feature_names, feature_names)
        # Snapshot each row before advancing an iterator that may reuse its mapping.
        while batch := [dict(row) for row in islice(rows, batch_size)]:
            yield self._transform(batch)

    def _transform(self, rows):
        numeric, categorical, mappings, names = self._state
        matrix = []
        counts = _new_counts()
        for index, row in enumerate(rows, 1):
            output = []
            for name in self.schema.feature_names:
                try:
                    value = self._value(name, row[name], name in numeric, counts)
                except ValueError as error:
                    raise RowTransformError(index, str(error)) from error
                if name in numeric:
                    stats = numeric[name]
                    if value is None:
                        counts["imputed"][name] += 1
                    filled = stats["fill"] if value is None else value
                    transformed = (filled - stats["center"]) / stats["scale"]
                    if not math.isfinite(transformed):
                        raise RowTransformError(index, f"Nonfinite transformed feature {name!r}")
                    output.append(float(transformed))
                else:
                    code = mappings[name].get(value, -1)
                    if code < 0 and self.config.unknown_category == "error":
                        raise RowTransformError(index, f"Unknown category in feature {name!r}")
                    if code < 0:
                        counts["unknown_category"][name] += 1
                    if self.config.categorical_encoding == "ordinal":
                        output.append(float(code))
                    else:
                        output.extend(float(index == code) for index in range(len(categorical[name])))
            matrix.append(output)
        return TransformResult(matrix, names, self.to_dict(), _quality(counts, len(matrix), len(matrix), names))

    def to_dict(self):
        if self._state is None:
            raise ValueError("No fitted state")
        numeric, categorical, _, names = self._state
        return {
            "format_version": STATE_VERSION,
            "schema": self.schema.to_dict(),
            "config": asdict(self.config),
            "numeric": {name: dict(stats) for name, stats in numeric.items()},
            "categories": {name: list(values) for name, values in categorical.items()},
            "feature_names": list(names),
            "fit_metadata": deepcopy(self._fit_metadata),
        }

    def save(self, path):
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2,
                                         allow_nan=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path, *, expected_schema=None, expected_sha256=None):
        payload = Path(path).read_bytes()
        if expected_sha256 is not None:
            if (not isinstance(expected_sha256, str) or len(expected_sha256) != 64
                    or any(c not in "0123456789abcdefABCDEF" for c in expected_sha256)):
                raise ValueError("Expected preprocessing checksum must be a SHA-256 hex digest")
            if hashlib.sha256(payload).hexdigest() != expected_sha256.lower():
                raise ValueError("Preprocessing state checksum mismatch")
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_json_object,
                          parse_constant=_invalid_json_constant)
        if not isinstance(data, dict):
            raise ValueError("Invalid preprocessing state")
        version = data.get("format_version")
        if type(version) is not int or version not in {1, STATE_VERSION}:
            raise ValueError("Unsupported preprocessing format version")
        required = {"format_version", "schema", "config", "numeric", "categories", "feature_names"}
        if version == STATE_VERSION:
            required.add("fit_metadata")
        if not required <= data.keys() or any(not isinstance(data[key], dict)
                                              for key in ("schema", "config", "numeric", "categories")):
            raise ValueError("Incomplete preprocessing state")
        schema_fields = data["schema"]
        if (not isinstance(schema_fields.get("metadata", {}), dict)
                or version == STATE_VERSION and set(schema_fields) != set(FeatureSchema.__dataclass_fields__)):
            raise ValueError("Incomplete preprocessing schema")
        config_fields = dict(data["config"])
        if version == 1:
            config_fields.setdefault("nan_as_missing", False)
        elif set(config_fields) != set(asdict(PreprocessingConfig())):
            raise ValueError("Incomplete preprocessing configuration")
        try:
            schema = FeatureSchema.from_dict(schema_fields)
            config = PreprocessingConfig(**config_fields)
        except (AttributeError, KeyError, TypeError, OverflowError) as error:
            raise ValueError("Invalid preprocessing schema or configuration") from error
        if expected_schema is not None and schema != expected_schema:
            raise ValueError("Saved schema does not match expected schema")
        processor = cls(schema, config)
        numeric, categories = data["numeric"], data["categories"]
        if set(numeric) != set(schema.numeric_features) or set(categories) != set(schema.categorical_features):
            raise ValueError("Fitted state does not match feature schema")
        for stats in numeric.values():
            try:
                valid = (isinstance(stats, dict) and set(stats) == {"fill", "center", "scale"}
                         and all(type(value) in {int, float} and math.isfinite(value) for value in stats.values())
                         and stats["scale"] > 0)
            except OverflowError:
                valid = False
            if not valid:
                raise ValueError("Invalid fitted numeric state")
        for values in categories.values():
            if (not isinstance(values, list) or not values or values[0] is not None or
                    any(not isinstance(value, str) for value in values[1:]) or
                    values[1:] != sorted(set(values[1:]))):
                raise ValueError("Invalid fitted category mapping")
        processor._set_state(numeric, categories)
        if not isinstance(data["feature_names"], list) or tuple(data["feature_names"]) != processor._state[3]:
            raise ValueError("Saved output feature order does not match fitted state")
        processor._fit_metadata = data.get("fit_metadata") if version == STATE_VERSION else {
            "fit_scope": "LEGACY_UNRECORDED", "training_sample_count": None,
            "training_dataset_fingerprint": None, "fingerprint_method": None,
            "constant_numeric_features": [], "near_constant_numeric_features": [], "quality": None,
        }
        _validate_fit_metadata(processor._fit_metadata, schema.numeric_features)
        return processor
