"""Read-only G2-01 Deauth evidence normalization and PKL window checks."""
import argparse
import csv
import hashlib
import json
from array import array
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .provenance import BlockProvenance
from .safe_pickle import read_numeric_pickle

PINS = {
    "AWID3_CSV_INVENTORY": "015371cb5cc81131d9a1bc862047ad103333cff9077126b0f22d85ce979f81cf",
    "AWID3_CSV_HEADERS": "62c86f7ad2c3982e6b1747ffac7959b194b73b6d5a64826baef1295746e474c4",
    "AWID3_CAPTURE_PROVENANCE": "7c751244245814e13d377be0de145a0847942c5bb43deec347412d63219167c7",
    "CSV_TO_PKL_EVIDENCE_MATRIX": "c4827f4370b505f164fa32eb55fc9f2a8b5e7bebb1c07743839b56262c210516",
}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def metadata(root, key):
    raw = (root / (key + ".json")).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PINS[key], "HANDOFF_HASH")
    return json.loads(raw)


def check_csv(path, item, header):
    require(digest(path) == item["sha256"], "CSV_HASH")
    labels = Counter()
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f, strict=True)
        require(next(rows, None) == header, "CSV_HEADER")
        for row in rows:
            require(len(row) == len(header), "CSV_WIDTH")
            labels[row[-1]] += 1
    require(labels == item["labels_valid_width"] and sum(labels.values()) == item["parsed_records"],
            "CSV_COUNTS")
    require(digest(path) == item["sha256"], "CSV_CHANGED")


def normalize(root, csv_root):
    headers = metadata(root, "AWID3_CSV_HEADERS")["headers"]
    evidence = {x["path"]: x for x in metadata(root, "AWID3_CAPTURE_PROVENANCE")["files"]}
    result = []
    for item in metadata(root, "AWID3_CSV_INVENTORY")["files"]:
        path = item["path"]
        if not path.startswith("CSV/1.Deauth/"):
            continue
        info = evidence[path]
        require(info["header_id"] == item["header_id"] and info["status"] == "UNRESOLVED"
                and info["capture_id"] is None and info["session_id"] is None, "CSV_JOIN")
        header = headers[item["header_id"]]
        require(len(header) == 254 and header[-1] == "Label", "HEADER_CONTRACT")
        if csv_root:
            check_csv(csv_root / path, item, header)
        result.append({**{k: item[k] for k in ("path", "sha256", "header_id", "parsed_records",
                                               "malformed", "valid_width")},
                       "missing_frames": info["missing_inside_range"],
                       "epoch_decreases": info["epoch_decreases"],
                       "source_capture_id": None, "source_session_id": None,
                       "source_sequence_id": None, "source_start_row": None,
                       "source_end_row": None, "provenance_status": "UNRESOLVED"})
    require(len(result) == 33, "CSV_COUNT")
    return result


def stitch(values, size, count):
    """Compare features exactly. Propagated labels can differ across windows."""
    stream = array("d")
    labels = Counter()
    transitions = []
    previous = None
    for block in range(count):
        start = block * size * 17
        label = values[start + 16]
        require(label in (0, 1), "BLOCK_CLASS")
        labels[str(int(label))] += 1
        if block and label != previous:
            transitions.append(block)
        previous = label
        for row in range(size):
            offset = start + row * 17
            require(values[offset + 16] == label, "BLOCK_LABEL")
            features = values[offset:offset + 16]
            index = (block * (size // 2) + row) * 16
            if index < len(stream):
                require(stream[index:index + 16] == features, "FEATURE_OVERLAP")
            else:
                stream.extend(features)
    return stream, labels, transitions


def run(args, report):
    matrix = metadata(args.handoff, "CSV_TO_PKL_EVIDENCE_MATRIX")
    report["csv"] = normalize(args.handoff, args.csv_root)
    report["csv_local"] = "VERIFIED_COPY" if args.csv_root else "NOT_RUN"
    baseline = None
    blocks = []
    report["windows"] = {}
    for size in (50, 100, 200):
        name = f"{size}_1_attack.pkl"
        item, = [x for x in matrix["pkl"] if Path(x["path"]).name == name]
        paths = list(args.pkl_root.rglob(name))
        require(len(paths) == 1, "PKL_MISSING_OR_DUPLICATE")
        path = paths[0]
        require(digest(path) == item["sha256"], "PKL_HASH")
        decoded = read_numeric_pickle(path)
        require(list(decoded.shape) == item["shape"] and digest(path) == item["sha256"], "PKL_SHAPE_OR_CHANGE")
        count = decoded.shape[0]
        stream, labels, changes = stitch(decoded.values, size, count)
        require(labels == item["labels_by_block"], "LABEL_COUNTS")
        if baseline is None:
            baseline = stream
        require(stream == baseline, "CROSS_SIZE_SEQUENCE")
        report["windows"][size] = dict(blocks=count, stride=size // 2, adjacent_matches=count - 1,
                                       labels=labels, label_change_indices=changes,
                                       sha256=item["sha256"], path=item["path"])
        for i in range(count):
            record = BlockProvenance("awid3_feature_fusion", "zenodo_v1", item["path"], size, i)
            blocks.append(dict(asdict(record), pkl_sha256=item["sha256"]))
    report["aligned_feature_rows"] = len(baseline) // 16
    with (args.out / "blocks.jsonl").open("x", encoding="utf8") as f:
        for block in blocks:
            print(json.dumps(block), file=f)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("handoff", "pkl-root", "csv-root", "out"):
        parser.add_argument("--" + flag, type=Path, required=flag != "csv-root")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    report = dict(g2="BLOCKED", lineage="UNRESOLVED", handoff_sha256=PINS,
                  tool_sha256=digest(Path(__file__)), error=None, candidate_count=None,
                  rejected_rows=None, csv_local="NOT_RUN", structural="INCOMPLETE",
                  matching=dict.fromkeys(("exact", "partial", "label", "row", "sequence", "block"), "NOT_RUN"))
    try:
        run(args, report)
        report["structural"] = "PASS"
    except (ValueError, OSError, csv.Error) as exc:
        report["error"] = str(exc) if str(exc).isidentifier() and str(exc).isupper() else type(exc).__name__
        raise SystemExit(2) from None
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
