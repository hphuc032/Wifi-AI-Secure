"""Offline inspection only. No native deserialization or serving capability."""
import hashlib
import json
import platform
import re
import stat
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Never

import numpy as np

RAW = "frame.len wlan.duration wlan.fc.type wlan.fc.subtype wlan.fc.frag wlan.fc.moredata wlan.fc.protected wlan.fc.pwrmgt wlan.fc.retry".split()
PREPARED = RAW[:2] + [f"fc_pair_{i:02}" for i in range(64)] + RAW[4:]
MULTI = "Normal (Re)Assoc Botnet Deauth Disas Evil_Twin Kr00k Krack Malware RogueAP SQL_Injection SSDP SSH Website_spoofing".split()
CLASSES = {"binary": ["Normal", "Attack"], "multiclass": MULTI}
FILES = {"model.ubj", "state.json", "reference.json"}
# DATA source.py at efa1671. These identify contracts, never model publishers.
DATA_CONTRACTS = {
    "AWID3_MODEL_FEATURE_CONTRACT_V1": "f64910d97abb1696aa540b0b25f253d1fbc8209846d002c615f4bd5ebe3c6e90",
    "AWID3_RAW_FEATURE_CONTRACT_V1": "0930209c412d0bf994e397f1de9d718fe02809f07d9dc7506bee704aa81c353c",
    "LABEL_POLICY_V1": "78bec413416b2e107ab2d74678f4a3a6a5f4b5df11f5b9010a2bd5e9e743d78c",
}
LIMITS = {"manifest.json": 16384, "SHA256SUMS": 2048, "model.ubj": 1048576,
          "report.json": 32768, "reference.json": 262144, "state.json": 16384}


@dataclass(frozen=True)
class M2Profile:
    directory: Path
    task: str
    observed_manifest_sha256: str  # inventory comparison only, never authenticates a publisher


@dataclass(frozen=True)
class M2ReplayAdapter:
    """Dormant boundary. Deliberately unregistered with FastAPI."""

    profile: M2Profile

    def predict_batch(self, batch: object) -> Never:
        # Neither local checksums nor caller metadata can authorize loading.
        raise PermissionError("M2_ARTIFACT_UNVERIFIED")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read_file(path):
    limit = LIMITS[path.name]
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, "unsafe file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) == info.st_size, "file size changed")
    return data


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def inspect_files(profile):
    return inspect_snapshot(profile)[:3]


def inspect_snapshot(profile):
    root = profile.directory
    observed = profile.observed_manifest_sha256
    require(profile.task in CLASSES and isinstance(observed, str) and re.fullmatch("[a-f0-9]{64}", observed),
            "invalid profile")
    require(stat.S_ISDIR(root.lstat().st_mode), "unsafe directory")
    manifest = read_file(root / "manifest.json")
    require(hashlib.sha256(manifest).hexdigest() == observed, "manifest digest")
    m = json.loads(manifest, object_pairs_hook=unique)
    require(set(m["files"]) == FILES and m["context"]["task"] == profile.task, "task/files")
    sums = {}
    for line in read_file(root / "SHA256SUMS").decode("ascii").splitlines():
        digest, name = line.split("  ")
        require(name not in sums, "duplicate checksum")
        sums[name] = digest
    require(set(sums) == LIMITS.keys() - {"SHA256SUMS"} and
            sums["manifest.json"] == observed, "inventory")
    docs = {}
    for name in sorted(sums.keys() - {"manifest.json"}):
        data = read_file(root / name)
        digest = hashlib.sha256(data).hexdigest()
        require(digest == sums[name], "internal checksum")
        if name in FILES:
            require(digest == m["files"][name], "manifest checksum")
        if name in ("state.json", "reference.json"):
            docs[name] = json.loads(data, object_pairs_hook=unique)
        elif name == "model.ubj":
            payload = data
    require(payload.startswith(b"{L" + (7).to_bytes(8, "big") + b"learner{"), "UBJ identity")
    return m, docs["state.json"], docs["reference.json"], payload


def validate_metadata(task, m, state):
    ctx = m["context"]
    require(task in CLASSES and set(m["files"]) == FILES
            and m["mapping"] == DATA_CONTRACTS
            and all(isinstance(d, str) and re.fullmatch("[a-f0-9]{64}", d)
                    for d in (*m["mapping"].values(), *m["files"].values(),
                              ctx["dataset"], ctx["split"], ctx["train_sha256"],
                              ctx["selection"], ctx["state_selection"], m["model_artifact_sha256"])),
            "identity")
    require(m["version"] == "m2-xgb/v1" and m["model_name"] == "xgboost"
            and m["model_version"] == "m2-v1" and ctx["family"] == "xgb"
            and ctx["task"] == task and ctx["ablate"] is False
            and m["source"] == state["source"] == "SYNTHETIC"
            and m["execution_mode"] == "EXPERIMENTAL", "profile")
    require(ctx.get("source", "SYNTHETIC") == "SYNTHETIC"
            and "evaluation" not in ctx and "capture_independent" not in ctx
            and "approval_sha256" not in ctx, "unsupported provenance")
    require(m["artifact_file_sha256"] == m["files"]["model.ubj"]
            and ctx["state_sha256"] == m["files"]["state.json"], "identity")
    require(ctx["data_commit"] == "efa1671fdcce3775100fed3fb7992b0ea1e7485a"
            and ctx["code_sha"] == state["code_sha"] == "be2d1e6a64d36a87fbc7739e780a4982c4248d57"
            and ctx["dataset"] == state["release_id"] and ctx["split"] == state["split_digest"]
            and ctx["train_sha256"] == state["train_sha256"] and ctx["seed"] == state["seed"] == 42
            and state["selector"] == "ALL" and state["fit_scope"] == "TRAIN_ONLY"
            and state["count"] == 448, "provenance")
    require(state["python"] == "3.11.9", "runtime versions")
    validate_projection_contract(task, m, state)


def validate_projection_contract(task, m, state):
    """Common projection/v1 schema and CPU environment, independent of trust policy."""
    ctx, spec = m["context"], state["spec"]
    require(m["class_order"] == CLASSES[task] and state["class_order"] == MULTI
            and m["raw_order"] == spec["raw"] == RAW
            and m["feature_order"] == spec["prepared"] == PREPARED
            and m["feature_dtype"] == spec["dtype"] == "<f8"
            and spec["version"] == "projection/v1" and spec["contract"] == "1.0.0-draft.1"
            and spec["scaling"] == "TRAIN_ONLY_MINMAX_UNCLIPPED"
            and spec["bounds"] == [[1, 4294967295], [0, 65535], [0, 3], [0, 15]] + [[0, 1]] * 5
            and spec["encoding"] == "16*type+subtype" and m["mapping"] == spec["hashes"], "schema")
    require(ctx["dependencies"] == {"numpy": "2.4.6", "xgboost": "3.1.3",
                                    "scikit-learn": "1.7.2", "torch": "2.10.0+cpu"}
            and platform.python_version() == "3.11.9"
            and state["numpy"] == np.__version__ and all(
                version(k) == ctx["dependencies"][k] for k in ("numpy", "xgboost", "scikit-learn")
            ), "runtime versions")


def matrix(rows, width):
    values = np.asarray(rows)
    require(values.shape == (257, width) and values.dtype == np.dtype("<f8")
            and np.isfinite(values).all() and all(type(x) is float for row in rows for x in row),
            "reference matrix")
    return values


def transform(raw, state):
    bounds = np.asarray(state["spec"]["bounds"])
    require(raw.dtype == np.dtype("<f8") and raw.ndim == 2 and raw.shape[1] == 9
            and 1 <= len(raw) <= 256 and np.equal(raw, np.floor(raw)).all()
            and (raw >= bounds[:, 0]).all() and (raw <= bounds[:, 1]).all(), "raw domain")
    low, high = np.asarray(state["minimum"]), np.asarray(state["maximum"])
    require(low.shape == high.shape == (2,) and np.isfinite([low, high]).all()
            and (high >= low).all() and (high == low).tolist() == state["constant"], "scale")
    out = np.zeros((len(raw), 71), dtype="<f8")
    np.divide(raw[:, :2] - low, high - low, out=out[:, :2], where=high != low)
    out[np.arange(len(raw)), 2 + (16 * raw[:, 2] + raw[:, 3]).astype(int)] = 1
    out[:, -5:] = raw[:, -5:]
    return out


def validate_reference_arrays(m, ref):
    raw = matrix(ref["raw"], 9)
    prepared = matrix(ref["prepared"], 71)
    probs = matrix(ref["probabilities"], len(m["class_order"]))
    require(((0 <= probs) & (probs <= 1)).all()
            and np.allclose(probs.sum(axis=1), 1, atol=1e-7, rtol=0)
            and isinstance(ref["predictions"], list) and len(ref["predictions"]) == 257
            and all(label in m["class_order"] for label in ref["predictions"]), "oracle")
    return raw, prepared


def validate_reference(m, state, ref):
    raw, prepared = validate_reference_arrays(m, ref)
    for start in range(0, 257, 256):
        batch = slice(start, start + 256)
        require(np.array_equal(transform(raw[batch], state), prepared[batch]), "prepared parity")
    return len(raw)


def inspect_profile(profile):
    try:
        m, state, ref = inspect_files(profile)
        validate_metadata(profile.task, m, state)
        rows = validate_reference(m, state, ref)
    except (KeyError, TypeError, AttributeError, OSError, RecursionError, OverflowError):
        raise ValueError("invalid M2 inventory or metadata") from None
    return {"task": profile.task, "observed_manifest_sha256": profile.observed_manifest_sha256,
            "projection_rows": rows, "trust": "UNVERIFIED", "activation": "BLOCKED"}
