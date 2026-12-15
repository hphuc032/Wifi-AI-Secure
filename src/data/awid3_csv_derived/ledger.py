"""Pinned exclusions precede width and feature checks."""
from collections import Counter
import hashlib

from .source import CLASSES, POLICY, SNAPSHOT, decode, require


class Ledger:
    def __init__(self, path, sources, snapshot=SNAPSHOT, synthetic_pin=None):
        selected = {s.path: s for s in sources}
        self.pending = {}
        totals = Counter()
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for line in stream:
                digest.update(line)
                entry = decode(line)
                totals[entry["raw_label"]] += 1
                require(entry["snapshot_id"] == snapshot and
                        entry["action"] == "TEMPORARY_QUARANTINE" and
                        entry["policy_version"] == "LABEL_POLICY_V1" and
                        entry["raw_label"] in {x["raw"] for x in POLICY["quarantine"]},
                        "ledger policy")
                if entry["path"] not in selected:
                    continue
                key = entry["path"], entry["logical_index"]
                require(key not in self.pending and
                        entry["csv_sha256"] == selected[key[0]].sha256, "ledger source")
                self.pending[key] = entry
        self.pin = digest.hexdigest()
        if synthetic_pin is None:
            require(self.pin == POLICY["ledger_sha256"] and
                    totals == {x["raw"]: x["count"] for x in POLICY["quarantine"]}, "ledger pin")
        else:
            require(self.pin == synthetic_pin and sum(totals.values()) == len(self.pending),
                    "fixture ledger pin")

    def classify(self, source, row):
        entry = self.pending.pop((source.path, row.ordinal), None)
        label = row.fields[-1] if row.fields else ""
        if entry is not None:
            require(entry["byte_offset"] == row.offset and entry["byte_length"] == row.length
                    and entry["record_sha256"] == row.checksum and entry["raw_label"] == label,
                    "ledger mismatch")
            return None
        require(len(row.fields) == 254, "row width")
        require(label in CLASSES, "unrecognized or unpinned label")
        return CLASSES.index(label)

    def finish(self):
        require(not self.pending, "unused quarantine entries")
