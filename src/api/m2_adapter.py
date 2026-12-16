"""Native M2 qualification. Only LocalM2Config opts into loopback replay."""
from dataclasses import dataclass
from hmac import compare_digest
from types import MappingProxyType
from pathlib import Path
import re

import numpy as np

from src.api.m2_preflight import (
    CLASSES, RAW, PREPARED, M2Profile, inspect_files, validate_metadata,
    validate_reference, validate_reference_arrays, transform, require, inspect_snapshot,
)

# Independent AI Owner confirmation relayed by the APP owner for APP-FINAL-05.
OWNER_PINS = MappingProxyType({
    "binary": "28d4898f34928d67dc6cad2547fd6d3d3d6dbcef3b487879963a392fbb857b50",
    "multiclass": "2d34bef0193001c301b2fa3b5daa5eae21dad57cad0584f816b61472998d6bcd",
})


@dataclass(frozen=True)
class M2Prediction:
    task: str
    model_name: str
    model_version: str
    class_order: tuple[str, ...]
    label: str
    probabilities: tuple[float, ...]
    confidence: None = None


def compare_identity(expected: str, measured: str, kind: str) -> None:
    """Only compare measurements. This cannot authenticate their origin."""
    if not all(isinstance(d, str) and re.fullmatch("[0-9a-f]{64}", d)
               for d in (expected, measured)):
        raise PermissionError("M2_IDENTITY_UNVERIFIED")
    if not compare_digest(expected, measured):
        raise PermissionError(f"M2_{kind}_MISMATCH")


@dataclass(frozen=True)
class M2RuntimeConfig:
    """Qualification-only configuration. No request-supplied identity overrides."""

    root: Path
    task: str

    def load(self):
        self.qualify()
        raise PermissionError("M2_LOCAL_PROFILE_REQUIRED")

    def qualify(self) -> dict[str, float]:
        """Run only with a reviewed task pin. Never return a native handle."""
        return self._validated()[0]

    def _authorized_snapshot(self):
        require(self.task in CLASSES, "unsupported M2 task")
        # Never source a pin from the package, request or regression expectations.
        pin = OWNER_PINS.get(self.task)
        if not pin:
            raise PermissionError("M2_ARTIFACT_UNVERIFIED")
        directory = self.root / f"xgb-{self.task}"
        profile = M2Profile(directory, self.task, pin)
        manifest, state, ref, payload = inspect_snapshot(profile)
        validate_metadata(self.task, manifest, state)
        return profile, manifest, state, ref, payload

    def _validated(self):
        profile, manifest, state, ref, payload = self._authorized_snapshot()
        raw, prepared = validate_reference_arrays(manifest, ref)
        projected = np.vstack([transform(raw[i:i + 256], state) for i in range(0, len(raw), 256)])
        require(np.array_equal(projected, prepared), "prepared parity")

        # AI csv_handoff.verify_package at be2d1e6 and 0a2f794. Only verified snapshot bytes
        # reach the native loader, never a freshly reopened filesystem path.
        from xgboost import XGBClassifier
        from src.models.verified_replay_bundle import loaded_model_sha256
        from src.models.xgboost_classifier import XGBoost, XGBoostConfig

        ctx = manifest["context"]
        config = XGBoostConfig(**ctx["parameters"])
        order = tuple(manifest["class_order"])
        model = XGBoost(tuple(PREPARED), order, config)
        backend = XGBClassifier(**ctx["parameters"], random_state=ctx["seed"], device="cpu")
        backend.load_model(bytearray(payload))
        require(backend.n_features_in_ == len(PREPARED)
                and tuple(backend.classes_) == tuple(range(len(order))), "backend schema")
        model._model, model.fitted_seed = backend, ctx["seed"]

        def verify():
            compare_identity(manifest["model_artifact_sha256"], loaded_model_sha256(model),
                             "FINGERPRINT")

        verify()
        deltas = {}
        for mode, matrix in (("raw", projected), ("prepared", prepared)):
            for size in (1, 255, 256, 257):
                outputs = []
                for start in range(0, size, 256):
                    rows = matrix[start:min(start + 256, size)].tolist()
                    verify()
                    scores = model.predict_proba(rows)
                    labels = model.predict(rows)
                    verify()
                    outputs.extend(M2Prediction(self.task, manifest["model_name"],
                                                manifest["model_version"], order, label, tuple(row))
                                   for label, row in zip(labels, scores, strict=True))
                deltas[f"{mode}/{size}"] = _compare(manifest, ref, outputs, size)
        return deltas, profile, model, manifest, state, ref


def offline_batches(profile: M2Profile, mode: str, names: tuple[str, ...]):
    """Check only the embedded evidence. Never accept caller-supplied Prepared rows."""
    require(mode in ("raw", "prepared"), "input mode")
    require(names == tuple(RAW if mode == "raw" else PREPARED), "feature order")
    manifest, state, ref = inspect_files(profile)
    validate_metadata(profile.task, manifest, state)
    raw, prepared = validate_reference_arrays(manifest, ref)
    rows = raw if mode == "raw" else prepared
    for start in range(0, len(rows), 256):
        part = rows[start:start + 256]
        if mode == "raw":
            part = transform(part, state)
            require(np.array_equal(part, prepared[start:start + len(part)]), "projection")
        yield part


def check_outputs(profile: M2Profile, outputs: tuple[M2Prediction, ...]) -> None:
    """Offline comparator for future measured predictions. Never generates labels."""
    manifest, state, ref = inspect_files(profile)
    validate_metadata(profile.task, manifest, state)
    validate_reference(manifest, state, ref)
    _compare(manifest, ref, outputs, len(ref["predictions"]))


def _compare(manifest, ref, outputs, count):
    require(len(outputs) == count, "prediction count")
    delta = 0.0
    for output, label, vector in zip(outputs, ref["predictions"][:count],
                                     ref["probabilities"][:count], strict=True):
        require(output.task == manifest["context"]["task"] and output.model_name == manifest["model_name"]
                and output.model_version == manifest["model_version"]
                and output.class_order == tuple(manifest["class_order"])
                and output.confidence is None and output.label == label, "prediction metadata")
        values = np.asarray(output.probabilities)
        require(values.shape == (len(vector),) and values.dtype.kind == "f"
                and np.all((values >= 0) & (values <= 1))
                and np.allclose(values, vector, atol=1e-7, rtol=0), "probability parity")
        delta = max(delta, float(np.abs(values - vector).max()))
    return delta
