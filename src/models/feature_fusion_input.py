"""Preparation boundary for Feature Fusion; DATA JSON format awaits verification."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from src.training.validation import names


FEATURE_NAMES = tuple(f"feature_{i:02d}" for i in range(16))


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


@dataclass(frozen=True)
class FusionMapping:
    canonical_labels: tuple[str, ...]
    normal_label: str
    mapping_digest: str

    def decode(self, code):
        if type(code) is not int or not 0 <= code < len(self.canonical_labels):
            raise ValueError("unknown DATA label code")
        return self.canonical_labels[code]

    def encode(self, label):
        if label not in self.canonical_labels:
            raise ValueError("unknown canonical label")
        return self.canonical_labels.index(label)

    def provenance(self):
        return {"mapping_version": "1.0", "mapping_sha256": self.mapping_digest,
                "label_field": "axis_16", "normal_label": self.normal_label,
                "normal_code": self.encode(self.normal_label), "feature_dtype": "float64",
                "feature_names": list(FEATURE_NAMES),
                "canonical_labels": list(self.canonical_labels)}


def read_normalized_mapping(path: Path) -> FusionMapping:
    """Read the provisional AI interchange shape, pending a DATA format cross-check."""
    content = path.read_bytes()
    value = json.loads(content, object_pairs_hook=_unique_object)
    expected = {"mapping_version", "feature_names", "feature_dtype", "label_field",
                "label_mapping", "normal_label"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("missing or unexpected mapping fields")
    if value["mapping_version"] != "1.0":
        raise ValueError("unsupported mapping version")
    if names(value["feature_names"], "feature_names") != FEATURE_NAMES:
        raise ValueError("feature order does not match Feature Fusion")
    if value["feature_dtype"] != "float64" or value["label_field"] != "axis_16":
        raise ValueError("expected float64 features and axis_16 label field")
    mapping = value["label_mapping"]
    if not isinstance(mapping, dict) or set(mapping) != {str(i) for i in range(14)}:
        raise ValueError("expected exactly DATA codes 0 through 13")
    labels = names(tuple(mapping[str(i)] for i in range(14)), "canonical_labels")
    if value["normal_label"] not in labels:
        raise ValueError("mapping lacks an explicit canonical Normal label")
    return FusionMapping(labels, value["normal_label"], sha256(content).hexdigest())


def validate_fusion_features(matrix: np.ndarray, feature_names):
    """Validate caller-provided ordered feature values without transforming them."""
    if names(feature_names, "feature_names") != FEATURE_NAMES:
        raise ValueError("missing, unexpected or out-of-order features")
    if (not isinstance(matrix, np.ndarray) or matrix.dtype != np.dtype("float64")
            or matrix.ndim != 2 or matrix.shape[1] != len(FEATURE_NAMES)):
        raise ValueError("expected an N-by-16 float64 matrix")
    if not np.isfinite(matrix).all():
        raise ValueError("features must be finite in this preparation path")
    return tuple(map(tuple, matrix.tolist()))


def predict_fixture_records(*, predictor, mapping, matrix, feature_names, model_name, model_version):
    """Represent synthetic smoke predictions without fabricating confidence or anomaly."""
    rows = validate_fusion_features(matrix, feature_names)
    if not rows:
        return []
    labels = tuple(predictor.predict(rows))
    if len(labels) != len(rows):
        raise ValueError("prediction row count mismatch")
    for label in labels:
        mapping.encode(label)
    return [{"predicted_label": label, "model_name": model_name, "model_version": model_version}
            for label in labels]
