"""M2 synthetic profile. No native model loader or externally trusted pins yet."""
from dataclasses import dataclass
from hmac import compare_digest
from hashlib import sha256
from types import MappingProxyType
from pathlib import Path
from typing import Never
import re

import numpy as np

from src.api.m2_preflight import (
    CLASSES, RAW, PREPARED, M2Profile, inspect_files, validate_metadata,
    validate_reference, validate_reference_arrays, transform, require, read_file,
)

OWNER_PINS = MappingProxyType({})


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
    """Server selection only. No override for the missing owner trust decision."""

    root: Path
    task: str

    def load(self) -> Never:
        require(self.task in CLASSES, "unsupported M2 task")
        # The trust store is intentionally empty. Never source a pin from the
        # package, request, offline profile or local regression expectations.
        pin = OWNER_PINS.get(self.task)
        if not pin:
            raise PermissionError("M2_ARTIFACT_UNVERIFIED")
        directory = self.root / f"xgb-{self.task}"
        measured = sha256(read_file(directory / "manifest.json")).hexdigest()
        compare_identity(pin, measured, "MANIFEST")
        profile = M2Profile(directory, self.task, pin)
        manifest, state, ref = inspect_files(profile)
        validate_metadata(self.task, manifest, state)
        validate_reference(manifest, state, ref)
        # No AI verifier available to measure the loaded serving instance.
        raise PermissionError("M2_VERIFIER_UNAVAILABLE")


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
    require(len(outputs) == len(ref["predictions"]), "prediction count")
    for output, label, vector in zip(outputs, ref["predictions"], ref["probabilities"], strict=True):
        require(output.task == profile.task and output.model_name == manifest["model_name"]
                and output.model_version == manifest["model_version"]
                and output.class_order == tuple(manifest["class_order"])
                and output.confidence is None and output.label == label, "prediction metadata")
        values = np.asarray(output.probabilities)
        require(values.shape == (len(vector),) and values.dtype.kind == "f"
                and np.all((values >= 0) & (values <= 1))
                and np.allclose(values, vector, atol=1e-7, rtol=0), "probability parity")
