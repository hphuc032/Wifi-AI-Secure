"""Server-owned, synchronous experimental XGBoost replay runtime."""
from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from src.alerts.rules import AlertPolicy
from src.api.inference import ExperimentalInference
from src.api.predictor_integration import FeatureBatch, PredictorMetadata

if TYPE_CHECKING:
    from src.models.verified_replay_bundle import VerifiedReplayBundle


class IdentityMismatch(Exception):
    """No output of this batch may be persisted."""


@dataclass(frozen=True)
class ReplayRuntimeConfig:
    artifact_path: Path
    manifest_path: Path
    mapping_path: Path
    state_path: Path
    policy: AlertPolicy

    def load(self) -> ReplayExecution:
        if os.getenv("WIFI_AI_RUNTIME_PROFILE", "xgboost") != "xgboost":
            raise ValueError("Replay requires the XGBoost profile")
        for path in (self.artifact_path, self.manifest_path, self.mapping_path, self.state_path):
            if not path.is_file():
                raise ValueError("Incomplete replay configuration")
        from src.models.model_artifact import load_verified_replay_bundle

        bundle = load_verified_replay_bundle(
            self.artifact_path, manifest_path=self.manifest_path,
            mapping_path=self.mapping_path, state_path=self.state_path,
        )
        if bundle.identity.model_name != "xgboost":
            raise ValueError("Unsupported replay model")
        return ReplayExecution(bundle, self.policy)


@dataclass(frozen=True, slots=True)
class ReplayExecution:
    bundle: VerifiedReplayBundle
    policy: AlertPolicy
    inference: ExperimentalInference = field(init=False)

    def __post_init__(self):
        metadata = PredictorMetadata.model_validate(self.bundle.metadata)
        object.__setattr__(self, "inference", ExperimentalInference(
            self.bundle, expected=metadata, policy=self.policy,
        ))

    def pin(self):
        try:
            identity = self.bundle.verify_identity(self.bundle.identity)
            return asdict(identity), identity.app_provenance()
        except Exception:
            raise IdentityMismatch from None

    def restore(self, pin):
        from src.models.verified_replay_bundle import VerifiedBundleIdentity

        try:
            expected = VerifiedBundleIdentity(**pin)
            if asdict(expected) != pin or type(expected.preprocessing_format_version) is not int:
                raise IdentityMismatch
            return self.bundle.verify_identity(expected)
        except Exception:
            raise IdentityMismatch from None

    @contextmanager
    def verified_batch(self, expected):
        from src.models.verified_replay_bundle import BundleVerificationError

        try:
            with self.bundle.verified_batch(expected):
                yield
        except BundleVerificationError:
            raise IdentityMismatch from None
        except Exception:
            # APP inference sanitizes predictor errors. Recheck integrity before
            # classifying an exception from inside the guarded operation.
            self.restore(asdict(expected))
            raise

    def prepare_batch(self, *, manifest, rows, replay_id, start_row):
        import numpy as np
        from src.data.preprocessing import TransformResult

        names = tuple(column.name for column in manifest.feature_columns)
        if names != tuple(column["name"] for column in self.bundle.metadata["features"]):
            raise IdentityMismatch
        state = self.bundle.preprocessing_metadata
        if manifest.input_mode == "raw":
            result = self.bundle.transform_raw(np.asarray(rows, dtype=np.float64), feature_names=names)
        elif manifest.input_mode == "prepared":
            # The caller declares prepared values. The route checks all declared
            # metadata against the stored pin before binding the verified state.
            result = TransformResult([list(row) for row in rows], names, state)
        else:
            raise IdentityMismatch
        if result.metadata != state or result.feature_names != names:
            raise IdentityMismatch
        return FeatureBatch(manifest.feature_schema_version, manifest.preprocessing_version,
                            result.feature_names, result.matrix)
