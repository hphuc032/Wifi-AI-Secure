"""Read-only checks for the private exploratory release. No model deserialization."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import MappingProxyType
from zipfile import ZipFile
import re
import stat

from src.api.m2_preflight import (
    CLASSES, DATA_CONTRACTS, LIMITS, M2Profile, inspect_snapshot,
    require, validate_projection_contract, validate_reference,
)

SOURCE = "AWID3_CSV_DERIVED"
DATA_SHA = "db035b5d5acb90d7e75bab8d648d23b3c065e94d"
AI_SHA = "0a2f794f8a1715d0792c10c0906421c8e8ce5f6c"
# Public DATA conditional.REVIEWED and temporal.PIN at DATA_SHA. Neither
# authorizes an APP deployment or authenticates an AI export.
REVIEWED = "0a47f82aa6d5ab7dcaf66de8308ef6c33158666976ca174bfa3053c68acc39d3"
SEQUENCE = "21e34a33220a48780b0870de24de564ca5020b3b02944680103eebdae385ca92"

# Transport measurements only. Do not populate the trust registry from these.
ZIP_DIGEST = "da8790a36b5d83b8cbb2d0863b24c39ca78bdde0b6939fec9b4172cf824442d9"
EXPECTED = MappingProxyType({
    "binary": "1495f4b03612354b3b4d8ee70f1aedf0aef52de4788b8aeb397e2f2371b4a681",
    "multiclass": "034a82cb98354111d6c0e4ca3106ece988162cf012c5b9637f729b1825e0c346",
})


def verify_delivery(archive: Path, root: Path):
    """Compare the exact measured ZIP to the external files without extracting."""
    info = archive.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 4 << 20, "archive bounds")
    with archive.open("rb") as stream:
        snapshot = stream.read((4 << 20) + 1)
    require(sha256(snapshot).hexdigest() == ZIP_DIGEST, "archive digest")

    names = {f"xgb-{task}/{name}": limit for task in EXPECTED for name, limit in LIMITS.items()}
    names["AWID3_VALIDATION.md"] = 64 << 10
    with ZipFile(BytesIO(snapshot)) as package:
        require(len(package.infolist()) == len(names) and set(package.namelist()) == set(names),
                "archive inventory")
        for name, limit in names.items():
            file = root / name
            require(stat.S_ISREG(file.lstat().st_mode) and package.getinfo(name).file_size <= limit,
                    "unsafe entry")
            with package.open(name) as entry, file.open("rb") as local:
                data = entry.read(limit + 1)
                require(len(data) <= limit and data == local.read(limit + 1), "delivery mismatch")


def check_metadata(task, manifest, state):
    ctx = manifest["context"]
    require(task in EXPECTED and ctx["task"] == task and ctx["family"] == "xgb"
            and ctx["ablate"] is False and manifest["model_name"] == "xgboost"
            and manifest["model_version"] == "m2-v1" and manifest["version"] == "m2-xgb/v1"
            and manifest["source"] == ctx["source"] == state["source"] == SOURCE
            and manifest["execution_mode"] == state["execution_mode"] == "EXPERIMENTAL"
            and ctx["evaluation"] == "EXPLORATORY" and ctx["capture_independent"] is False,
            "unsupported AWID3 scope")
    require(ctx["approval_sha256"] == REVIEWED and ctx["sequence_sha256"] == SEQUENCE
            and ctx["data_commit"] == ctx["state_code_sha"] == state["code_sha"] == DATA_SHA
            and ctx["code_sha"] == AI_SHA and ctx["dataset"] == state["release_id"]
            and ctx["split"] == state["split_digest"] and ctx["seed"] == state["seed"] == 42
            and ctx["train_sha256"] == state["train_sha256"]
            and ctx["selection"] == ctx["state_selection"], "release binding")
    require(manifest["artifact_file_sha256"] == manifest["files"]["model.ubj"]
            and ctx["state_sha256"] == manifest["files"]["state.json"]
            and manifest["mapping"] == DATA_CONTRACTS, "artifact binding")
    for digest in (manifest["model_artifact_sha256"], *manifest["files"].values(),
                   *(ctx[k] for k in ("selection", "split", "dataset", "train_sha256",
                                      "assignment_sha256", "candidate_sha256", "snapshot"))):
        require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest), "digest format")
    support = ctx["partition_support"]
    require(set(support) == {"TRAIN", "VALIDATION"}, "partitions")
    for partition, count in (("TRAIN", 9703916), ("VALIDATION", 2233767)):
        counts = support[partition]
        require(set(counts) == set(CLASSES["multiclass"])
                and all(type(v) is int and v > 0 for v in counts.values())
                and sum(counts.values()) == count, "partition support")
    require(state["count"] == sum(support["TRAIN"].values())
            and state["fit_scope"] == "TRAIN_ONLY" and state["selector"] == "ALL"
            and len(state["minimum"]) == len(state["maximum"]) == 2
            and all(a <= lo <= hi <= b for (a, b), lo, hi in zip(
                ((1, 4294967295), (0, 65535)), state["minimum"], state["maximum"], strict=True)),
            "frozen preprocessing")
    validate_projection_contract(task, manifest, state)


def inspect_release(root: Path, task: str):
    require(task in EXPECTED, "unsupported task")
    profile = M2Profile(root / f"xgb-{task}", task, EXPECTED[task])
    manifest, state, ref, _ = inspect_snapshot(profile)
    check_metadata(task, manifest, state)
    return validate_reference(manifest, state, ref)
