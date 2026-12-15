"""Internal snapshot integrity only. Publisher authenticity is not asserted."""
import hashlib
import json
import stat
from dataclasses import dataclass
from pathlib import Path

from src.data.g2_internal import check_header, check_summary, digest


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate key")
    return result


def decode(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=reject_constant)


def reject_constant(_):
    raise ValueError("nonfinite JSON")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


DOC = Path(__file__).resolve().parents[3] / "docs/data"
SPEC = DOC / "awid3_csv_derived_v0_1_0"
SUMMARY = decode((DOC / "G2_INTERNAL_V1.json").read_bytes())
SNAPSHOT = check_summary(SUMMARY)
PINS = {
    "AWID3_MODEL_FEATURE_CONTRACT_V1": "f64910d97abb1696aa540b0b25f253d1fbc8209846d002c615f4bd5ebe3c6e90",
    "AWID3_RAW_FEATURE_CONTRACT_V1": "0930209c412d0bf994e397f1de9d718fe02809f07d9dc7506bee704aa81c353c",
    "LABEL_POLICY_V1": "78bec413416b2e107ab2d74678f4a3a6a5f4b5df11f5b9010a2bd5e9e743d78c",
}


def contract(name):
    data = (SPEC / (name + ".json")).read_bytes().replace(b"\r\n", b"\n")
    require(sha(data) == PINS[name], "Wave 1 pin")
    return decode(data)


MODEL, RAW, POLICY = map(contract, PINS)
HEADER = [x["name"] for x in RAW["features"]] + ["Label"]
check_header(SUMMARY, SNAPSHOT, HEADER, digest(HEADER))
ORDER = tuple(MODEL["baseline_raw_order"])
PREPARED = tuple(MODEL["prepared_order"])
CLASSES = tuple(POLICY["class_order"])
INDEX = tuple(HEADER.index(name) for name in ORDER)


@dataclass(frozen=True)
class Source:
    path: str
    size: int
    sha256: str
    logical_records: int


def safe(path):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode) and
            not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "linked source")
    return info


def inventory(root):
    safe(root)
    files = {}
    def visit(folder):
        require(stat.S_ISDIR(safe(folder).st_mode), "source directory")
        for path in folder.iterdir():
            info = safe(path)
            if stat.S_ISDIR(info.st_mode):
                visit(path)
            else:
                require(stat.S_ISREG(info.st_mode) and path.suffix == ".csv", "unexpected file")
                files[path.relative_to(root).as_posix()] = info.st_size
    visit(root / "CSV")
    return files


def verify_snapshot(root, manifest, *, sample=(), synthetic=False):
    """Validate inventory. Each selected file is hashed before reading by iter_records."""
    data = manifest.read_bytes()
    pin = sha(data)
    if not synthetic:
        require(pin == RAW["source"]["manifest_sha256"], "CSV manifest pin")
    obj = decode(data)
    if synthetic:
        require(obj["scope"] == "SYNTHETIC" and not sample, "fixture scope")
    else:
        require(obj["source_sha256"] == RAW["source"]["archive_sha256"]
                and len(obj["files"]) == 745, "archive identity")
    files = [Source(**{k: item[k] for k in Source.__annotations__}) for item in obj["files"]]
    sizes = {x.path: x.size for x in files}
    require(files and len(files) == len(sizes) and sizes == inventory(root), "source inventory")
    require(len(set(sample)) == len(sample) and set(sample) <= sizes.keys(), "sample selection")
    selected = [x for x in files if not sample or x.path in sample]
    return sorted(selected, key=lambda x: x.path.encode()), pin, obj.get("ledger_sha256")
