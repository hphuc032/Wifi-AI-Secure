"""Isolated localhost APP profile. Offline verification never grants replay."""
from contextlib import closing
from dataclasses import dataclass
from hmac import compare_digest
import json
from pathlib import Path
import sqlite3
from types import MappingProxyType
from typing import ClassVar

from fastapi.responses import JSONResponse

from src.api.awid3_adapter import AWID3Verifier, approval_for
from src.api.awid3_preflight import EXPECTED, SOURCE
from src.api.m2_preflight import require
from src.api.m2_replay import M2Execution
from src.api.replay_runtime import IdentityMismatch

# Hoàng Phúc, 2026-12-16, conditional approval effective for localhost
# EXPERIMENTAL only. Exact Validation prefixes (257 rows), Raw and Prepared.
# Only results and provenance may persist. No caller or environment overrides.
_REFERENCE_GRANTS = MappingProxyType({
    "binary": (
        "1495f4b03612354b3b4d8ee70f1aedf0aef52de4788b8aeb397e2f2371b4a681",
        "a8e715144d020d82139dc902b5a86521cc3825f3f1a6a7eb30c593a9981d01b9",
    ),
    "multiclass": (
        "034a82cb98354111d6c0e4ca3106ece988162cf012c5b9637f729b1825e0c346",
        "0ecbd1b8dd6f5b1c8d27cb53b510003943d4a11910e76d0c5c6f83f3f3307a54",
    ),
})


def _replay_rights(task):
    approval = approval_for(task)
    grant = _REFERENCE_GRANTS.get(task)
    if not grant or grant[0] != approval.manifest:
        raise PermissionError("AWID3_REFERENCE_REPLAY_NOT_AUTHORIZED")
    return approval, grant[1]


@dataclass(frozen=True)
class LocalAWID3Config:
    root: Path
    task: str
    loopback_only: ClassVar = True

    def load(self):
        return AWID3Execution(self)


class AWID3Execution(M2Execution):
    source_prefix = SOURCE

    def reference_payload(self, mode):
        require(mode in ("raw", "prepared"), "unsupported mode")
        return self._fixtures[mode]

    def verify_csv(self, manifest, payload, count):
        require(count == 257, "complete Validation reference required")
        super().verify_csv(manifest, payload, count)

    def validate_history(self, events, manifest, replay_id, start):
        """Fail before commit on any additional or altered detail, even nested."""
        for index, event in enumerate(events, start):
            alert = event.predicted_label != "Normal"
            require(event.predicted_label in self.metadata.canonical_labels
                    and event.confidence is None and event.alert is alert
                    and event.details == {
                        "inference_mode": "experimental",
                        "anomaly_score": None,
                        "classification": {"reason": "label_match" if alert else "no_label_rule",
                                           "severity": "MEDIUM" if alert else None},
                        "anomaly": {"reason": "anomaly_disabled", "severity": None},
                        "replay": {"replay_id": replay_id, "row_index": index,
                                   "input_mode": manifest.input_mode, "execution_mode": "EXPERIMENTAL"},
                        "model_artifact_sha256": self._projection.model_artifact_sha256,
                        "preprocessing_state_sha256": self._projection.preprocessing_state_sha256,
                    }, "unsafe event history")

    def _load_profile(self, config):
        require(type(config) is LocalAWID3Config, "AWID3 configuration required")
        _, reference = _replay_rights(config.task)
        result = AWID3Verifier(config.root, config.task)._validated()
        manifest = result[3]
        require(manifest["files"]["reference.json"] == reference, "reference grant mismatch")
        return result

    def __init__(self, config):
        super().__init__(config)
        self._pin.update(reference_scope="AWID3 Validation Reference",
                         evaluation="EXPLORATORY", capture_independent=False,
                         fit_count=self._state["count"], split_digest=self._state["split_digest"],
                         train_sha256=self._state["train_sha256"])

    def _trusted_pin(self):
        approval, reference = _replay_rights(self.profile.task)
        if (self._pin["files"]["reference.json"] != reference
                or self._pin["model_artifact_sha256"] != approval.fingerprint):
            raise IdentityMismatch
        return approval.manifest


def database_for(directory: Path, task: str) -> Path:
    """Use one dedicated file per task. Reject foreign histories before startup."""
    require(task in EXPECTED, "unknown task")
    root = directory.resolve()
    require(root.is_dir() and not root.is_relative_to(Path(__file__).resolve().parents[2]),
            "external demo directory required")
    path = root / f"awid3-experimental-{task}.sqlite3"
    if path.is_symlink():
        raise ValueError("unsafe database")
    if path.exists():
        require(path.is_file() and path.stat().st_nlink == 1, "unsafe database")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            source = f"{SOURCE}_{task}"
            require(db.execute("SELECT 1 FROM replay_runs WHERE csv_payload IS NOT NULL LIMIT 1")
                    .fetchone() is None, "unexpected stored payload")
            require(db.execute("SELECT 1 FROM detection_events WHERE source <> ? LIMIT 1",
                               (source,)).fetchone() is None, "foreign event history")
            if db.execute("SELECT 1 FROM detection_events LIMIT 1").fetchone():
                _replay_rights(task)
            for name, data in db.execute("SELECT input_source, provenance_json FROM replay_runs"):
                pin = json.loads(data)["bundle_identity"]
                require(name == source and pin["source"] == SOURCE and pin["task"] == task
                        and pin["manifest_sha256"] == EXPECTED[task], "foreign replay history")
                approval, reference = _replay_rights(task)
                require(pin["files"]["reference.json"] == reference
                        and pin["model_artifact_sha256"] == approval.fingerprint
                        and pin["reference_scope"] == "AWID3 Validation Reference"
                        and pin["execution_mode"] == "EXPERIMENTAL", "unapproved replay history")
    return path


def create_local_app(root: Path, directory: Path, task: str, token: str):
    from src.api.main import create_app

    app = create_app(database_for(directory, task), experimental_inference_token=token,
                     experimental_replay_runtime=LocalAWID3Config(root, task))

    @app.middleware("http")
    async def restrict_writes(request, call_next):
        # Only authenticated replay routes may write in this private demo.
        if not request.client or request.client.host not in ("127.0.0.1", "::1"):
            return JSONResponse({"detail": "Local demo only"}, status_code=403)
        if request.method not in ("GET", "HEAD") and not (
            request.method == "POST" and request.url.path.startswith("/experimental/replays")
        ):
            return JSONResponse({"detail": "Disabled for this profile"}, status_code=403)
        if request.url.path.startswith("/experimental/replays") and app.state.replay_execution is None:
            header = request.headers.get("authorization", "").encode()
            if not compare_digest(header, b"Bearer " + token.encode()):
                return JSONResponse({"detail": "Authentication required"}, status_code=401,
                                    headers={"WWW-Authenticate": "Bearer"})
            return JSONResponse({"detail": "AWID3 replay unavailable"}, status_code=503)
        return await call_next(request)

    return app
