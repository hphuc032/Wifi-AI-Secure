"""Verified loaded-model identity for experimental replay."""
from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
import sys
from pathlib import Path
from threading import RLock
from typing import TYPE_CHECKING, Union

import numpy as np

from src.models.experimental_predictor import ExperimentalPredictor, _verified_bytes
from src.models.random_forest import RandomForest
from src.models.xgboost_classifier import XGBoost

if TYPE_CHECKING:
    from src.models.feedforward import FeedForward
    from src.data.preprocessing import TransformResult

ReplayModel = Union[RandomForest, XGBoost, "FeedForward"]
PredictionRecords = list[dict[str, str]]


class BundleVerificationError(ValueError):
    """The loaded bundle does not match the trusted or replay identity."""


def _is_fitted_adapter(model: ReplayModel) -> bool:
    # An existing FeedForward instance already has its defining module loaded.
    module = sys.modules.get("src.models.feedforward")
    cls = type(model)
    supported = cls is RandomForest or cls is XGBoost or cls is getattr(module, "FeedForward", None)
    return supported and model._model is not None


def loaded_model_sha256(model: ReplayModel) -> str:
    """Fingerprint fitted inference state using the versioned AI format v1."""
    if not _is_fitted_adapter(model):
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


@dataclass(frozen=True, slots=True)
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

    def app_provenance(self) -> dict[str, str | int]:
        """Project onto APP's existing VerifiedReplayProvenance shape."""
        result = asdict(self)
        del result["execution_mode"]
        return result


@dataclass(frozen=True, init=False, slots=True, eq=False)
class VerifiedReplayBundle:
    """Own an isolated fitted runtime for experimental replay and APP inference."""

    _predictor: ExperimentalPredictor = field(repr=False)
    _mapping_path: Path
    _state_path: Path
    _expected: VerifiedBundleIdentity
    _lock: RLock = field(repr=False)

    def __init__(
        self, mapping_path: str | Path, state_path: str | Path, *,
        model: ReplayModel, expected: VerifiedBundleIdentity, model_training_source: str,
    ) -> None:
        """Take a private snapshot of a trusted fitted adapter and load verified DATA bytes."""
        if hasattr(self, "_lock"):
            raise BundleVerificationError("a verified runtime cannot be reinitialized")
        if type(expected) is not VerifiedBundleIdentity:
            raise BundleVerificationError("a trusted bundle identity is required")
        if not _is_fitted_adapter(model):
            raise BundleVerificationError("unsupported or unfitted model")
        mapping_path, state_path = Path(mapping_path).resolve(), Path(state_path).resolve()
        predictor = ExperimentalPredictor.load(
            mapping_path, state_path, mapping_digest=expected.feature_mapping_sha256,
            state_digest=expected.preprocessing_state_sha256, model=deepcopy(model),
            model_name=expected.model_name, model_version=expected.model_version,
            model_training_source=model_training_source,
        )
        object.__setattr__(self, "_predictor", predictor)
        object.__setattr__(self, "_mapping_path", mapping_path)
        object.__setattr__(self, "_state_path", state_path)
        object.__setattr__(self, "_expected", expected)
        object.__setattr__(self, "_lock", RLock())
        self.verify_identity(expected)

    @classmethod
    def load(
        cls, mapping_path: str | Path, state_path: str | Path, *,
        model: ReplayModel, expected: VerifiedBundleIdentity, model_training_source: str,
    ) -> VerifiedReplayBundle:
        """Load a private bundle using an identity from trusted deployment configuration."""
        return cls(mapping_path, state_path, model=model, expected=expected,
                   model_training_source=model_training_source)

    @property
    def identity(self) -> VerifiedBundleIdentity:
        """Return the frozen identity pinned at initialization."""
        return self._expected

    @property
    def metadata(self) -> dict[str, object]:
        """Return APP PredictorMetadata fields without exposing runtime objects."""
        return self._predictor.metadata

    @property
    def mapping_metadata(self) -> dict[str, object]:
        """Return a detached copy of the parsed, verified mapping."""
        return deepcopy(self._predictor._mapping_metadata)

    @property
    def preprocessing_metadata(self) -> dict[str, object]:
        """Return a detached fitted-state snapshot matching DATA TransformResult.metadata."""
        return deepcopy(self._predictor._state)

    def _verify_locked(self, expected: VerifiedBundleIdentity) -> VerifiedBundleIdentity:
        if type(expected) is not VerifiedBundleIdentity or expected != self._expected:
            raise BundleVerificationError("replay bundle identity mismatch")
        p = self._predictor
        if (p._processor.to_dict() != p._state
                or p._model.evaluation_provenance() != p._model_provenance):
            raise BundleVerificationError("loaded preprocessing or model metadata changed")
        try:
            _, mapping = _verified_bytes(self._mapping_path, expected.feature_mapping_sha256)
            _, state = _verified_bytes(self._state_path, expected.preprocessing_state_sha256)
        except (OSError, ValueError) as exc:
            raise BundleVerificationError("experimental DATA artifact checksum unavailable or mismatched") from exc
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

    def verify_identity(self, expected: VerifiedBundleIdentity) -> VerifiedBundleIdentity:
        """Verify the runtime against the identity held by trusted startup or replay storage."""
        with self._lock:
            return self._verify_locked(expected)

    def verify(self, expected: VerifiedBundleIdentity) -> VerifiedBundleIdentity:
        """Keep the existing AI verification entry point for callers."""
        return self.verify_identity(expected)

    @contextmanager
    def verified_batch(self, expected: VerifiedBundleIdentity) -> Iterator[None]:
        """Hold one bundle lock across a synchronous APP transform and inference sequence.

        Use this same bundle as the PredictorAdapter predictor. Commit only after
        successful context exit. Obtain expected from trusted replay storage.
        """
        with self._lock:
            self._verify_locked(expected)
            yield
            self._verify_locked(expected)

    def transform_raw(
        self, matrix: np.ndarray, *, feature_names: Sequence[str],
    ) -> TransformResult:
        """Verify and apply the fitted DATA transform once to ordered float64 raw rows."""
        with self.verified_batch(self.identity):
            return self._predictor.transform_raw(matrix, feature_names=feature_names)

    def predict_transformed(self, result: TransformResult) -> PredictionRecords:
        """Verify and predict from a DATA result with exact fitted metadata, without transforming."""
        with self.verified_batch(self.identity):
            return self._predictor.predict_transformed(result)

    def predict_raw(self, matrix: np.ndarray, *, feature_names: Sequence[str]) -> PredictionRecords:
        """Verify, transform once and predict while holding the same runtime lock."""
        with self.verified_batch(self.identity):
            return self._predictor.predict_raw(matrix, feature_names=feature_names)

    def predict(self, features: Sequence[Sequence[float]]) -> PredictionRecords:
        """Preserve APP's Predictor protocol for previously prepared and validated rows."""
        with self.verified_batch(self.identity):
            return self._predictor.predict(features)
