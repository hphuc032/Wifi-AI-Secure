"""Owner-approved offline qualification. No HTTP or replay rights are implied."""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Never

from src.api.awid3_preflight import EXPECTED, REVIEWED, check_metadata
from src.api.m2_adapter import M2RuntimeConfig, compare_identity
from src.api.m2_preflight import M2Profile, inspect_snapshot, require


@dataclass(frozen=True)
class Approval:
    manifest: str
    fingerprint: str
    decision: str
    scope: str


# Independently relayed AI Owner approval for APP integration, 2026-12-16.
# Public hashes only. No caller-supplied path, header or environment trust override.
SCOPE = "EXPLORATORY_XGB_BINARY_MULTICLASS"
APPROVALS = MappingProxyType({
    "binary": Approval(
        "1495f4b03612354b3b4d8ee70f1aedf0aef52de4788b8aeb397e2f2371b4a681",
        "3bd674088f787547f2eca432958cee7fd257a18823c2205d1b53f73417394263",
        "0a47f82aa6d5ab7dcaf66de8308ef6c33158666976ca174bfa3053c68acc39d3", SCOPE),
    "multiclass": Approval(
        "034a82cb98354111d6c0e4ca3106ece988162cf012c5b9637f729b1825e0c346",
        "22013a5a781b4fbeb4409b3918b5a5efe9f9c4bb23d55916659e44ff2a36a31b",
        "0a47f82aa6d5ab7dcaf66de8308ef6c33158666976ca174bfa3053c68acc39d3", SCOPE),
})


def approval_for(task):
    approval = APPROVALS.get(task)
    if not approval or approval.scope != SCOPE or approval.decision != REVIEWED:
        raise PermissionError("AWID3_APPROVAL_REQUIRED")
    compare_identity(approval.manifest, EXPECTED[task], "MANIFEST")
    return approval


@dataclass(frozen=True)
class AWID3Verifier(M2RuntimeConfig):
    """Reuse the pinned CPU verifier only after AWID3-specific authorization."""

    def _authorized_snapshot(self):
        approval = approval_for(self.task)
        profile = M2Profile(self.root / f"xgb-{self.task}", self.task, approval.manifest)
        manifest, state, reference, payload = inspect_snapshot(profile)
        check_metadata(self.task, manifest, state)
        compare_identity(approval.fingerprint, manifest["model_artifact_sha256"], "FINGERPRINT")
        require(manifest["context"]["approval_sha256"] == approval.decision, "decision mismatch")
        return profile, manifest, state, reference, payload

    def load(self) -> Never:
        raise PermissionError("AWID3_OFFLINE_ONLY")
