"""Read only the APP-AI-COMPAT-02 archive pinned by the receiving owner."""
import csv
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import stat
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from src.models.feature_fusion_input import FEATURE_NAMES
from src.models.model_artifact import TrustedModelManifest


ZIP_SHA256 = "3684c269cc2ca5c348b5b20a2b409518aa098713dd1102a9c735473fa981b0bb"
# Receiver policy only. The pinned archive does not declare an adapter version.
ZIP_FORMAT = "app-xgboost-synthetic-zip/v1"
CHUNK = 64 * 1024
MAX_ZIP = MAX_ENTRY = 1024 * 1024
MAX_TOTAL = 3 * 1024 * 1024
NAMES = frozenset({
    "batch_parity.json", "identity.json", "manifest.json", "mapping.json",
    "prepared.csv", "probe.json", "raw.csv", "README.md", "references.json",
    "requirements-ai-xgboost.txt", "state.json", "validation.json",
    "xgboost.model", "SHA256SUMS.txt",
})


def _snapshot(archive):
    info = archive.lstat()
    if stat.S_ISLNK(info.st_mode):
        raise ValueError("Archive symlink is not allowed")
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_ZIP:
        raise ValueError("Invalid archive size or type")
    digest = sha256()
    snapshot = BytesIO()
    with archive.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            if snapshot.tell() + len(chunk) > MAX_ZIP:
                raise ValueError("Archive grew beyond limit")
            digest.update(chunk)
            snapshot.write(chunk)
    if snapshot.tell() != info.st_size or digest.hexdigest() != ZIP_SHA256:
        raise ValueError("Untrusted archive")
    snapshot.seek(0)
    return snapshot


def _read_entries(z):
    entries = z.infolist()
    if len(entries) > len(NAMES):
        raise ValueError("Too many entries")
    seen = set()
    declared = 0
    for item in entries:
        if item.orig_filename != item.filename or item.filename not in NAMES:
            raise ValueError("Unexpected entry name")
        if item.filename in seen:
            raise ValueError("Duplicate entry")
        seen.add(item.filename)
        if (item.flag_bits or item.compress_type != ZIP_DEFLATED
                or not stat.S_ISREG(item.external_attr >> 16)
                or item.external_attr & 0x10):
            raise ValueError("Unsupported ZIP entry")
        declared += item.file_size
        if item.file_size > MAX_ENTRY or declared > MAX_TOTAL:
            raise ValueError("Declared size exceeds limit")
    if seen != NAMES:
        raise ValueError("Incomplete archive")

    files = {}
    total = 0
    for item in entries:
        data = BytesIO()
        with z.open(item) as stream:
            while chunk := stream.read(CHUNK):
                total += len(chunk)
                if data.tell() + len(chunk) > MAX_ENTRY or total > MAX_TOTAL:
                    raise ValueError("Expanded size exceeds limit")
                data.write(chunk)
        if data.tell() != item.file_size:
            raise ValueError("Entry size mismatch")
        files[item.filename] = data.getvalue()
    lines = files.pop("SHA256SUMS.txt").decode("ascii").splitlines()
    sums = {name: digest for digest, name in (line.split() for line in lines)}
    if len(lines) != len(files) or sums != {
        name: sha256(data).hexdigest() for name, data in files.items()
    }:
        raise ValueError("Entry checksum mismatch")
    return files, sums


def validate_predictions(records, model_name, model_version, class_order):
    if not isinstance(model_version, str) or not model_version.strip():
        raise ValueError("Missing manifest model_version")
    if not isinstance(records, list) or not records:
        raise ValueError("Missing reference records")
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"Invalid reference record {index}")
        if record.get("model_version") != model_version:
            raise ValueError(f"Reference model_version mismatch at row {index}")
        if record.get("model_name") != model_name or record.get("predicted_label") not in class_order:
            raise ValueError(f"Reference identity or label mismatch at row {index}")


def receive(archive: Path, directory: Path, *, adapter_format=ZIP_FORMAT):
    if adapter_format != ZIP_FORMAT:
        raise ValueError("Unsupported handoff adapter format")
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    with _snapshot(archive) as snapshot, ZipFile(snapshot) as z:
        files, sums = _read_entries(z)

    def read(name):
        return json.loads(files[name + ".json"])

    identity, manifest = read("identity"), read("manifest")
    assert identity["original_file_hashes"].items() <= sums.items()
    assert identity["identity"] == manifest
    assert identity["calibration"] == "NOT_CALIBRATED"
    assert manifest["artifact_file_sha256"] == sums["xgboost.model"]
    assert files["xgboost.model"].startswith(b"wifi-ai-model-v1\n")
    for file, key in (("mapping.json", "feature_mapping_sha256"),
                      ("state.json", "preprocessing_state_sha256")):
        assert sha256(files[file].replace(b"\r\n", b"\n")).hexdigest() == manifest[key]
    mapping, state = read("mapping"), read("state")
    names = list(FEATURE_NAMES)
    assert [(c["index"], c["canonical_name"], c["dtype"]) for c in mapping["features"]] == [
        (i, name, "float64") for i, name in enumerate(names)
    ]
    assert state["feature_names"] == manifest["feature_order"] == names
    assert state["fit_metadata"]["fit_scope"] == "EXPERIMENTAL"
    assert state["format_version"] == manifest["preprocessing_format_version"]
    ref, probe = read("references"), read("probe")
    order = [mapping["class_names"][str(i)] for i in range(14)]
    assert ref["class_order"] == manifest["class_order"] == identity["classes"] == order
    validate_predictions(ref["records"], manifest["model_name"], manifest.get("model_version"), order)
    validate_predictions(probe["expected_predictions"], manifest["model_name"],
                         manifest.get("model_version"), order)
    assert ref["source"] == "synthetic" and ref["execution_mode"] == "EXPERIMENTAL"
    assert probe["feature_order"] == ref["feature_order"] == names
    assert len(ref["records"]) == 1024
    assert np.shape(ref["probabilities"]) == (1024, 14)

    def matrix(file):
        rows = csv.reader(StringIO(files[file].decode("utf-8")), strict=True)
        assert next(rows) == names
        values = np.asarray(list(rows), dtype=np.float64)
        assert values.shape == (1024, 16) and np.isfinite(values).all()
        return values

    raw, prepared = matrix("raw.csv"), matrix("prepared.csv")
    np.testing.assert_array_equal(probe["raw_input"], raw[:3])
    assert probe["expected_predictions"] == ref["records"][:3]
    parity = read("batch_parity")
    assert [case["rows"] for case in parity] == [255, 256, 257, 1024]
    for case in parity:
        n = case["rows"]
        assert case["chunks"] == [min(256, n - i) for i in range(0, n, 256)]
        assert (case["atol"], case["rtol"]) == (1e-6, 0)
        assert case["labels_equal"] and case["raw_prepared_equal"]

    # Caller owns the temporary directory. Roll back only files created here.
    with ExitStack() as rollback:
        for file in ("manifest.json", "mapping.json", "state.json", "raw.csv",
                     "prepared.csv", "xgboost.model"):
            path = directory / file
            with path.open("xb") as output:
                rollback.callback(path.unlink, missing_ok=True)
                output.write(files[file])
            if file == "manifest.json":
                pin = TrustedModelManifest.read(path)
                assert pin.model_family == "xgboost" and pin.artifact_file == "xgboost.model"
        rollback.pop_all()
    return pin, raw, prepared, ref


def prefitted_files(archive, directory):
    """Same return layout as the synthetic generator, without fitting anything."""
    pin, raw, _, ref = receive(Path(archive), directory)
    return (directory / pin.artifact_file, directory / "manifest.json",
            directory / "mapping.json", directory / "state.json", raw, ref["records"])
