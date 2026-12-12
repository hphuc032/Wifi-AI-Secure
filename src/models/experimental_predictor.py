"""Experimental Feature Fusion inference using the DATA and APP boundaries."""
from __future__ import annotations

from collections.abc import Sequence
from hashlib import sha256
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import numpy as np

from src.models.feature_fusion_input import FEATURE_NAMES
from src.models.base import EvaluationProvenance
from src.training.validation import names, require_sequence

if TYPE_CHECKING:
    from src.data.preprocessing import TransformResult


def _verified_bytes(path, expected):
    content = Path(path).read_bytes()
    digest = sha256(content.replace(b"\r\n", b"\n")).hexdigest()
    if digest != expected.lower():
        raise ValueError("experimental artifact checksum mismatch")
    return content, digest


class ExperimentalPredictor:
    """Expose the APP predictor protocol without importing APP from AI."""

    @classmethod
    def load(cls, mapping_path, state_path, *, mapping_digest, state_digest,
             model, model_name, model_version, model_training_source):
        """Load trusted experimental artifacts for a caller-attested synthetic fit."""
        from src.data.feature_mapping import FeatureMapping
        from src.data.preprocessing import DataPreprocessor

        mapping_bytes, mapping_digest = _verified_bytes(mapping_path, mapping_digest)
        state_bytes, state_digest = _verified_bytes(state_path, state_digest)
        # Load the exact verified bytes through DATA's path-based APIs.
        with TemporaryDirectory() as folder:
            checked_mapping = Path(folder) / "mapping.json"
            checked_state = Path(folder) / "state.json"
            checked_mapping.write_bytes(mapping_bytes)
            checked_state.write_bytes(state_bytes)
            mapping = FeatureMapping.load(checked_mapping)
            processor = DataPreprocessor.load(checked_state, expected_schema=mapping.to_schema())
        return cls(mapping, processor, model, model_name, model_version, mapping_digest, state_digest,
                   model_training_source=model_training_source)

    def __init__(self, mapping, processor, model, model_name, model_version,
                 mapping_digest, state_digest, *, model_training_source):
        if model_training_source != "synthetic":
            raise ValueError("experimental predictor requires a synthetic training attestation")
        if not isinstance(model, EvaluationProvenance):
            raise ValueError("model must provide fitted evaluation provenance")
        if (mapping.mapping_version != "1.0" or mapping.label_name != "axis_16"
                or tuple((f.canonical_name, f.dtype) for f in mapping.features)
                != tuple((name, "float64") for name in FEATURE_NAMES)):
            raise ValueError("unsupported Feature Fusion raw schema")
        raw_labels = tuple(sorted(mapping.label_mapping, key=mapping.label_mapping.__getitem__))
        if tuple(mapping.label_mapping[raw] for raw in raw_labels) != tuple(range(14)):
            raise ValueError("expected exactly DATA codes 0–13")
        self._raw_labels = raw_labels
        self._labels = names(tuple(mapping.class_names[raw] for raw in raw_labels), "class names")
        if "Normal" not in self._labels:
            raise ValueError("DATA mapping has no Normal class name")
        self._mapping_metadata = mapping.to_dict()
        self._state = processor.to_dict()
        self._columns = names(self._state["feature_names"], "transformed feature names")
        if (self._state["schema"] != mapping.to_schema().to_dict()
                or self._state["fit_metadata"]["fit_scope"] != "EXPERIMENTAL"
                or mapping.label_name in self._columns):
            raise ValueError("expected matching experimental preprocessing state")
        self._model = model
        self._model_order = names(model.class_order, "model class order")
        if tuple(model.feature_names) != self._columns or set(self._model_order) != set(self._labels):
            raise ValueError("model feature or class schema does not match DATA")
        self._processor = processor
        self._identity = names((model_name,), "model name")[0], names((model_version,), "model version")[0]
        self._digests = mapping_digest, state_digest
        self._model_training_source = model_training_source
        self._model_provenance = model.evaluation_provenance()
        if (self._model_provenance.get("model_name") != model_name
                or type(self._model_provenance.get("seed")) is not int
                or tuple(self._model_provenance.get("feature_names", ())) != self._columns
                or tuple(self._model_provenance.get("class_order", ())) != self._model_order):
            raise ValueError("fitted model provenance does not match predictor metadata")

    @property
    def metadata(self):
        """Fields accepted by APP PredictorMetadata.model_validate."""
        return {
            "model_name": self._identity[0], "model_version": self._identity[1],
            "feature_schema_version": self._state["schema"]["schema_version"],
            "preprocessing_version": str(self._state["format_version"]),
            "features": tuple({"name": name, "dtype": "float"} for name in self._columns),
            "canonical_labels": self._labels, "confidence_calibrated": False, "anomaly": None,
        }

    def provenance(self, *, inference_input_source):
        return {
            **self.metadata, "model_training_source": self._model_training_source,
            "training_source_evidence": "caller_attestation",
            "preprocessing_fit_scope": "EXPERIMENTAL", "inference_input_source": inference_input_source,
            "mapping_version": "1.0", "mapping_sha256_lf": self._digests[0],
            "preprocessing_sha256_lf": self._digests[1], "raw_features": FEATURE_NAMES,
            "raw_dtype": "float64", "model_class_order": self._model_order,
        }

    def decode_data_code(self, code):
        if type(code) is not int or not 0 <= code < len(self._labels):
            raise ValueError("unknown DATA code")
        return self._raw_labels[code], self._labels[code]

    def encode_label(self, label):
        return self._labels.index(label)

    @property
    def normal_code(self):
        return self.encode_label("Normal")

    def transform_raw(self, matrix: np.ndarray, *, feature_names: Sequence[str]) -> TransformResult:
        """Validate raw Feature Fusion rows and apply the already fitted state once."""
        if names(feature_names, "raw feature names") != FEATURE_NAMES:
            raise ValueError("raw feature order does not match DATA")
        if (type(matrix) is not np.ndarray or matrix.dtype != np.dtype("float64")
                or matrix.ndim != 2 or matrix.shape[1] != len(FEATURE_NAMES)):
            raise ValueError("expected raw N-by-16 float64 matrix")
        return self._processor.transform(matrix, feature_names=FEATURE_NAMES)

    def predict_raw(self, matrix, *, feature_names):
        return self.predict_transformed(self.transform_raw(matrix, feature_names=feature_names))

    def predict_transformed(self, result):
        from src.data.preprocessing import TransformResult

        if (type(result) is not TransformResult or result.feature_names != self._columns
                or result.metadata != self._state):
            raise ValueError("transformed schema or fitted state does not match DATA")
        return self.predict(result.matrix)

    def predict(self, features):
        """APP protocol receives ordered, schema-validated FeatureMatrix rows."""
        rows = tuple(tuple(require_sequence(row, "row")) for row in
                     require_sequence(features, "features"))
        if any(len(row) != len(self._columns)
               or any(type(value) is not float or not isfinite(value) for value in row)
               for row in rows):
            raise ValueError("expected finite float rows matching the transformed schema")
        if not rows:
            return []
        if self._model.evaluation_provenance() != self._model_provenance:
            raise ValueError("fitted model provenance changed after binding")
        labels = tuple(self._model.predict(rows))
        if len(labels) != len(rows) or any(label not in self._model_order for label in labels):
            raise ValueError("model output does not match the declared labels or row count")
        return [{"predicted_label": label, "model_name": self._identity[0],
                 "model_version": self._identity[1]} for label in labels]
