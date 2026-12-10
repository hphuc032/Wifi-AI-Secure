"""Prepare DATA Feature Fusion v1.0 output for the existing APP adapter."""

import hashlib
import json
from itertools import islice
from math import isfinite
from pathlib import Path
from typing import Literal

import numpy as np

from src.api.predictor_integration import (
    FeatureBatch,
    FeatureMatrix,
    PredictorInputError,
    PredictorMetadata,
    PredictorMetadataError,
)
from src.data.feature_mapping import FeatureMapping
from src.data.preprocessing import TransformResult

FEATURE_NAMES = tuple(f"feature_{index:02d}" for index in range(16))
MAPPING_SHA256 = "eb5f6d9095ab56f5c6a8308bd27c42b60727ad2e028238b2a63814ee0459ad6c"
MAX_BATCH_ROWS = 4096
MAX_MAPPING_BYTES = 64 * 1024


class DataPredictorBridge:
    """Validate transformed features and build an immutable APP FeatureBatch."""

    def __init__(
        self,
        mapping_path: Path,
        *,
        expected: PredictorMetadata,
        mode: Literal["technical", "official"],
        max_rows: int = MAX_BATCH_ROWS,
    ) -> None:
        if mode not in ("technical", "official"):
            raise ValueError("mode must be technical or official")
        if type(max_rows) is not int or not 1 <= max_rows <= MAX_BATCH_ROWS:
            raise ValueError(f"max_rows must be between 1 and {MAX_BATCH_ROWS}")
        # Verify and parse the same bytes. Only checkout line endings are normalized.
        with mapping_path.open("rb") as stream:
            mapping_bytes = stream.read(MAX_MAPPING_BYTES + 1)
        if len(mapping_bytes) > MAX_MAPPING_BYTES:
            raise PredictorMetadataError(f"mapping exceeds {MAX_MAPPING_BYTES} bytes")
        mapping_bytes = mapping_bytes.replace(b"\r\n", b"\n")
        if hashlib.sha256(mapping_bytes).hexdigest() != MAPPING_SHA256:
            raise PredictorMetadataError("Feature Fusion mapping checksum mismatch (LF convention)")
        mapping = FeatureMapping.from_dict(json.loads(mapping_bytes))
        schema = mapping.to_schema()
        labels = tuple(
            mapping.class_names[raw]
            for raw, _ in sorted(mapping.label_mapping.items(), key=lambda item: item[1])
        )
        if (
            expected.feature_schema_version != schema.schema_version
            or tuple((field.name, field.dtype) for field in expected.features)
            != tuple((name, "float") for name in FEATURE_NAMES)
            or expected.canonical_labels != labels
        ):
            raise PredictorMetadataError("predictor metadata does not match Feature Fusion v1.0")
        self._schema = schema.to_dict()
        self._preprocessing_version = expected.preprocessing_version
        self._mode = mode
        self._max_rows = max_rows

    def prepare(self, result: TransformResult) -> FeatureBatch:
        if type(result) is not TransformResult:
            raise PredictorInputError("expected DATA TransformResult (use .features for labeled results)")
        if type(result.feature_names) is not tuple or result.feature_names != FEATURE_NAMES:
            raise PredictorInputError("expected feature_00 through feature_15 in order; exclude axis_16")
        metadata = result.metadata
        if type(metadata) is not dict or metadata.get("schema") != self._schema:
            raise PredictorInputError("transformed DATA schema does not match verified mapping")
        version = metadata.get("format_version")
        if type(version) is not int or str(version) != self._preprocessing_version:
            raise PredictorInputError("preprocessing version mismatch")
        fit_metadata = metadata.get("fit_metadata")
        scope = fit_metadata.get("fit_scope") if isinstance(fit_metadata, dict) else None
        if scope not in ("EXPERIMENTAL", "TRAIN_ONLY"):
            raise PredictorInputError("unsupported or missing preprocessing fit scope")
        if self._mode == "official" and scope != "TRAIN_ONLY":
            raise PredictorInputError("official inference requires TRAIN_ONLY preprocessing")
        return FeatureBatch(
            schema_version=self._schema["schema_version"],
            preprocessing_version=str(version),
            feature_names=FEATURE_NAMES,
            rows=self._prepare_rows(result.matrix),
        )

    def _check_row_limit(self, count: int) -> None:
        if count > self._max_rows:
            raise PredictorInputError(f"batch has {count} rows; maximum is {self._max_rows}")

    def _prepare_rows(self, matrix: object) -> FeatureMatrix:
        if type(matrix) is np.ndarray:
            if matrix.ndim != 2 or matrix.shape[1] != len(FEATURE_NAMES):
                raise PredictorInputError(f"expected an N x 16 array, got shape {matrix.shape}")
            self._check_row_limit(matrix.shape[0])
            if matrix.dtype != np.dtype("float64"):
                raise PredictorInputError(f"expected native float64 array, got {matrix.dtype}")
            snapshot = matrix.copy()
            if not np.isfinite(snapshot).all():
                raise PredictorInputError("matrix contains NaN or Infinity")
            return tuple(tuple(row) for row in snapshot.tolist())

        if type(matrix) is not list:
            raise PredictorInputError("expected DATA list rows or a plain ndarray; array subclasses are unsupported")
        batch_snapshot = tuple(islice(matrix, self._max_rows + 1))
        self._check_row_limit(len(batch_snapshot))
        rows = []
        for index, row in enumerate(batch_snapshot):
            if type(row) is not list:
                raise PredictorInputError(f"row {index} must contain 16 features")
            snapshot = tuple(islice(row, len(FEATURE_NAMES) + 1))
            if len(snapshot) != len(FEATURE_NAMES):
                raise PredictorInputError(f"row {index} must contain 16 features")
            if any(type(value) is not float or not isfinite(value) for value in snapshot):
                raise PredictorInputError(f"row {index} must contain finite Python floats")
            rows.append(snapshot)
        return tuple(rows)
