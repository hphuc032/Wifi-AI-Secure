"""Verified loaded-model identity for experimental replay."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from src.models.experimental_predictor import ExperimentalPredictor, _verified_bytes
from src.models.feedforward import FeedForward
from src.models.random_forest import RandomForest
from src.models.xgboost_classifier import XGBoost


class BundleVerificationError(ValueError):
    """The loaded bundle does not match the trusted or replay identity."""


def loaded_model_sha256(model):
    """Fingerprint fitted inference state using the versioned AI format v1."""
    if type(model) not in (RandomForest, XGBoost, FeedForward) or model._model is None:
        raise BundleVerificationError("unsupported or unfitted model")
    backend = model._model
    digest = sha256(b"wifi-ai-loaded-model-v1\0")

    def add(data):
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)

    def metadata(value):
        add(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())

    def array(value):
        value = np.asarray(value)
        dtype = value.dtype.newbyteorder("<")
        metadata([dtype.str, value.shape])
        add(value.astype(dtype, copy=False).tobytes(order="C"))

    metadata(model.evaluation_provenance())
    metadata([model.feature_names, model.class_order])
    if type(model) is RandomForest:
        metadata(backend.classes_.tolist())
        for tree in backend.estimators_:
            state = tree.tree_.__getstate__()
            metadata([state["max_depth"], state["node_count"]])
            # Structured dtype padding is not part of the inference state.
            for field in state["nodes"].dtype.names:
                metadata(field)
                array(state["nodes"][field])
            array(state["values"])
    elif type(model) is XGBoost:
        booster = backend.get_booster()
        add(booster.save_raw(raw_format="ubj"))
        metadata([backend.classes_.tolist(), backend.get_params()["missing"]
                  if not np.isnan(backend.missing) else "NaN"])
        metadata(getattr(booster, "best_iteration", None))
    else:
        metadata(repr(backend))
        for key, tensor in sorted(backend.state_dict().items()):
            metadata(key)
            array(tensor.detach().cpu().numpy())
    return digest.hexdigest()


@dataclass(frozen=True)
class VerifiedBundleIdentity:
    model_name: str
    model_version: str
    model_artifact_sha256: str
    feature_mapping_version: str
    feature_mapping_sha256: str
    preprocessing_format_version: int
    preprocessing_version: str
    preprocessing_state_sha256: str
    fit_scope: str
    feature_schema_version: str
    execution_mode: str = "EXPERIMENTAL"

    def app_provenance(self):
        """Project onto APP's existing VerifiedReplayProvenance shape."""
        result = asdict(self)
        del result["execution_mode"]
        return result


@dataclass(frozen=True)
class VerifiedReplayBundle:
    """APP Predictor and verification entry point on the same pinned instance."""

    _predictor: ExperimentalPredictor
    _mapping_path: Path
    _state_path: Path
    _expected: VerifiedBundleIdentity

    @classmethod
    def load(cls, mapping_path, state_path, *, model, expected, model_training_source):
        """Bind an existing fitted model to an independently configured identity."""
        if not isinstance(expected, VerifiedBundleIdentity):
            raise BundleVerificationError("a trusted bundle identity is required")
        mapping_path, state_path = Path(mapping_path).resolve(), Path(state_path).resolve()
        predictor = ExperimentalPredictor.load(
            mapping_path, state_path, mapping_digest=expected.feature_mapping_sha256,
            state_digest=expected.preprocessing_state_sha256, model=model,
            model_name=expected.model_name, model_version=expected.model_version,
            model_training_source=model_training_source,
        )
        bundle = cls(predictor, mapping_path, state_path, expected)
        bundle.verify(expected)
        return bundle

    @property
    def metadata(self):
        return self._predictor.metadata

    def verify(self, expected):
        """Compare the trusted current bundle to the identity pinned by the replay."""
        if expected != self._expected:
            raise BundleVerificationError("replay bundle identity mismatch")
        p = self._predictor
        if (p._processor.to_dict() != p._state
                or p._model.evaluation_provenance() != p._model_provenance):
            raise BundleVerificationError("loaded preprocessing or model metadata changed")
        _, mapping = _verified_bytes(self._mapping_path, expected.feature_mapping_sha256)
        _, state = _verified_bytes(self._state_path, expected.preprocessing_state_sha256)
        if (mapping, state) != p._digests:
            raise BundleVerificationError("loaded DATA artifacts do not match verified bytes")
        meta = p.metadata
        actual = VerifiedBundleIdentity(
            meta["model_name"], meta["model_version"], loaded_model_sha256(p._model),
            p._state["schema"]["metadata"]["mapping_version"], mapping,
            p._state["format_version"], meta["preprocessing_version"], state,
            p._state["fit_metadata"]["fit_scope"], meta["feature_schema_version"],
        )
        if actual != expected:
            raise BundleVerificationError("loaded model artifact or bundle metadata mismatch")
        return actual

    def predict(self, features):
        self.verify(self._expected)
        records = self._predictor.predict(features)
        self.verify(self._expected)
        return records
