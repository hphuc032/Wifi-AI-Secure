"""Offline verification of internal G2 metadata. Never authorizes inference."""
import hashlib
import json
from pathlib import Path

PIN = "8129471c036fa7e49d44dd910f18217ee612ff8d8d66ae1d29a81cbee5bbb588"


def digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def check_summary(summary):
    """Require this exact versioned policy, input identities and blocked gates."""
    if digest(summary) != PIN:
        raise ValueError("SUMMARY_PIN")
    if digest(summary["identities"]) != summary["snapshot_id"]:
        raise ValueError("SNAPSHOT")
    return summary["snapshot_id"]


def check_header(summary, binding, columns, checksum):
    """Validate the complete ordered header for an already identified snapshot."""
    if binding != check_summary(summary):
        raise ValueError("SNAPSHOT")
    if (not isinstance(columns, list) or len(columns) != 254
            or not all(type(c) is str for c in columns)
            or len(set(columns)) != 254 or columns[-1] != "Label"):
        raise ValueError("SCHEMA")
    if checksum != summary["identities"]["header_sha256"] or digest(columns) != checksum:
        raise ValueError("HEADER_DIGEST")


if __name__ == "__main__":
    path = Path("docs/data/G2_INTERNAL_V1.json")
    print(check_summary(json.loads(path.read_bytes())))
