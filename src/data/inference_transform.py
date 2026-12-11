"""DATA-10 inference boundary for a supplied fitted preprocessing artifact."""

import math

from .preprocessing import DataPreprocessor, LabeledTransformResult, TransformResult


def _model_names(names):
    if isinstance(names, (str, bytes, dict, set, frozenset)):
        raise ValueError("model schema: expected ordered feature names")
    try:
        names = tuple(names)
    except TypeError as error:
        raise ValueError("model schema: expected ordered feature names") from error
    if (not names or any(not isinstance(name, str) or not name.strip() for name in names)
            or len(set(names)) != len(names)):
        raise ValueError("model schema: feature names must be nonblank and unique")
    return names


def validate_model_input(result, model_feature_names):
    """Validate the DATA TransformResult contract expected by a model."""
    names = _model_names(model_feature_names)
    if not isinstance(result, TransformResult) or result.feature_names != names:
        raise ValueError("model input: output feature names, count or order do not match model schema")
    if not isinstance(result.matrix, list):
        raise ValueError("model input: expected a two-dimensional DATA matrix")
    for index, row in enumerate(result.matrix, 1):
        if not isinstance(row, list) or len(row) != len(names):
            raise ValueError(f"model input row {index}: expected {len(names)} features")
        for name, value in zip(names, row):
            if type(value) is not float or not math.isfinite(value):
                raise ValueError(f"model input row {index}: feature {name!r} must be a finite float")
    return result


class InferenceTransformer:
    """Load a fitted state once and return checked DATA results, without fitting."""

    def __init__(self, state_path, *, expected_schema, model_feature_names,
                 mode="official", expected_state_sha256=None):
        if mode not in ("official", "technical"):
            raise ValueError("inference mode: expected official or technical")
        if expected_schema is None:
            raise ValueError("input schema: expected_schema is required")
        self._names = _model_names(model_feature_names)
        try:
            self._processor = DataPreprocessor.load(
                state_path, expected_schema=expected_schema, expected_sha256=expected_state_sha256
            )
        except (OSError, UnicodeError) as error:
            raise ValueError("preprocessing state: unable to read valid UTF-8 state") from error
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"preprocessing state: {error}") from error
        state = self._processor.to_dict()
        scope = state["fit_metadata"]["fit_scope"]
        if scope == "LEGACY_UNRECORDED" or (mode == "official" and scope != "TRAIN_ONLY"):
            raise ValueError("preprocessing state: official requires TRAIN_ONLY; technical also accepts EXPERIMENTAL")
        if tuple(state["feature_names"]) != self._names:
            raise ValueError("model schema: fitted output feature names, count or order do not match")
        self.fit_scope = scope

    def state_metadata(self):
        """Return a detached snapshot of validated fitted-state metadata."""
        return self._processor.to_dict()

    @staticmethod
    def _raw(value):
        if isinstance(value, (TransformResult, LabeledTransformResult)):
            raise ValueError("raw input: received already-transformed data")

    def transform(self, rows, *, feature_names=None):
        self._raw(rows)
        try:
            result = self._processor.transform(rows, feature_names=feature_names)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"raw input: {error}") from error
        return validate_model_input(result, self._names)

    def transform_batches(self, rows, batch_size=4096, *, feature_names=None):
        self._raw(rows)
        batches = self._processor.transform_batches(rows, batch_size, feature_names=feature_names)
        index = 1
        while True:
            try:
                result = next(batches)
            except StopIteration:
                return
            except (TypeError, ValueError, OverflowError) as error:
                raise ValueError(f"raw input batch {index}: {error}") from error
            yield validate_model_input(result, self._names)
            index += 1

    def transform_records(self, records):
        self._raw(records)
        try:
            result = self._processor.transform_records(records)
        except (AttributeError, TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"labeled input: {error}") from error
        validate_model_input(result.features, self._names)
        return result
