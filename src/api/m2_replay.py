"""Opt-in loopback synthetic replay. Only canonical prefixes of the pinned inputs."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from threading import RLock
from typing import ClassVar, Literal

import numpy as np
from pydantic import Field, model_validator

from src.alerts.rules import AlertPolicy, LabelRule
from src.api.inference import ExperimentalInference
from src.api.m2_adapter import M2RuntimeConfig, OWNER_PINS
from src.api.m2_preflight import PREPARED, RAW, inspect_files, require, transform
from src.api.predictor_integration import FeatureBatch, PredictorMetadata
from src.api.replay_routes import ReplayFeatureColumn, ReplayManifest, VerifiedReplayProvenance
from src.api.replay_runtime import IdentityMismatch
from src.app.csv_replay import CsvLimits
from src.models.verified_replay_bundle import loaded_model_sha256


class M2Provenance(VerifiedReplayProvenance):
    fit_scope: Literal["TRAIN_ONLY"]


class M2Manifest(ReplayManifest):
    provenance_type: ClassVar = M2Provenance
    limits: ClassVar = CsvLimits(max_rows=257, max_columns=71)
    feature_columns: tuple[ReplayFeatureColumn, ...] = Field(min_length=9, max_length=71)
    fit_scope: Literal["TRAIN_ONLY"]

    @model_validator(mode="after")
    def validate_feature_contract(self):
        names = RAW if self.input_mode == "raw" else PREPARED
        require([col.name for col in self.feature_columns] == names, "M2 feature order")
        return self


def canonical_csv(mode, rows):
    require(mode in ("raw", "prepared") and 1 <= len(rows) <= 257, "M2 fixture")
    names = RAW if mode == "raw" else PREPARED
    lines = [",".join(names)] + [",".join(map(repr, row)) for row in rows]
    return ("\n".join(lines) + "\n").encode("ascii")


@dataclass(frozen=True)
class LocalM2Config(M2RuntimeConfig):
    loopback_only: ClassVar = True

    def load(self):
        return M2Execution(self)


class M2Execution:
    manifest_type = M2Manifest
    source_prefix = "synthetic_m2"

    def _trusted_pin(self):
        return OWNER_PINS[self.profile.task]

    def _load_profile(self, config):
        require(type(config) is LocalM2Config, "synthetic profile required")
        return config._validated()

    def __init__(self, config):
        _, self.profile, self._model, m, state, ref = self._load_profile(config)
        self._lock = RLock()
        self._source = f"{self.source_prefix}_{config.task}"
        self._projection = M2Provenance(
            model_name=m["model_name"], model_version=m["model_version"],
            model_artifact_sha256=m["model_artifact_sha256"],
            feature_mapping_version=state["spec"]["contract"],
            feature_mapping_sha256=m["mapping"]["AWID3_MODEL_FEATURE_CONTRACT_V1"],
            feature_schema_version=m["version"], preprocessing_format_version=1,
            preprocessing_version=state["spec"]["version"],
            preprocessing_state_sha256=m["files"]["state.json"], fit_scope=state["fit_scope"])
        self._pin = dict(self._projection.model_dump(), task=config.task,
                         manifest_sha256=self.profile.observed_manifest_sha256,
                         execution_mode=m["execution_mode"], source=m["source"],
                         files=m["files"], mapping=m["mapping"], class_order=m["class_order"])
        self._fixtures = {mode: canonical_csv(mode, ref[mode]) for mode in ("raw", "prepared")}
        self._state = state
        self.metadata = PredictorMetadata(
            model_name=m["model_name"], model_version=m["model_version"],
            feature_schema_version=m["version"], preprocessing_version=state["spec"]["version"],
            features=tuple(dict(name=name, dtype="float") for name in PREPARED),
            canonical_labels=m["class_order"], confidence_calibrated=False, anomaly=None)
        policy = AlertPolicy(
            model_name=m["model_name"], model_version=m["model_version"],
            known_labels=m["class_order"], confidence_calibrated=False, anomaly_rule=None,
            label_rules=tuple(LabelRule(label=label, severity="MEDIUM", min_confidence=None)
                              for label in m["class_order"] if label != "Normal"))
        self.inference = ExperimentalInference(self, expected=self.metadata, policy=policy)

    def declaration(self, mode):
        names = RAW if mode == "raw" else PREPARED
        return self.manifest_type(**self.app_provenance(), input_source=self._source, input_mode=mode,
                          training_source_declared=self._pin["source"],
                          feature_columns=[dict(name=name, dtype="float64") for name in names])

    def verify_csv(self, manifest, payload, count):
        require(1 <= count <= 257 and manifest == self.declaration(manifest.input_mode), "M2 profile")
        expected = b"".join(self._fixtures[manifest.input_mode].splitlines(True)[:count + 1])
        require(sha256(payload).digest() == sha256(expected).digest() and payload == expected,
                "M2 fixture mismatch")

    def app_provenance(self):
        return self._projection.model_dump()

    def pin(self):
        self.restore(self._pin)
        return self._pin.copy(), self.app_provenance()

    def restore(self, pin):
        with self._lock:
            try:
                require(pin == self._pin and self._trusted_pin() == pin["manifest_sha256"],
                        "M2 pin")
                _, state, _ = inspect_files(self.profile)
                require(state == self._state and loaded_model_sha256(self._model)
                        == self._projection.model_artifact_sha256, "M2 identity")
            except Exception:
                raise IdentityMismatch from None
            return self

    @contextmanager
    def verified_batch(self, expected):
        with self._lock:
            if expected is not self:
                raise IdentityMismatch
            self.restore(self._pin)
            try:
                yield
            finally:
                self.restore(self._pin)

    def prepare_batch(self, *, manifest, rows, replay_id, start_row):
        require(1 <= len(rows) <= 256 and manifest == self.declaration(manifest.input_mode),
                "M2 batch")
        matrix = np.asarray(rows, dtype="<f8")
        if manifest.input_mode == "raw":
            matrix = transform(matrix, self._state)
        require(matrix.shape == (len(rows), 71) and np.isfinite(matrix).all(), "M2 prepared")
        return FeatureBatch(self.metadata.feature_schema_version, self.metadata.preprocessing_version,
                            tuple(PREPARED), matrix.tolist())

    def predict(self, features):
        return [dict(model_name=self.metadata.model_name, model_version=self.metadata.model_version,
                     predicted_label=label, confidence=None, anomaly_score=None)
                for label in self._model.predict(features)]
