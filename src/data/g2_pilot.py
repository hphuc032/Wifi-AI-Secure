"""Read-only G2-01 Deauth evidence normalization and PKL window checks."""
import argparse
import csv
import gzip
import hashlib
import io
import math
import tempfile
import json
from array import array
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .feature_mapping import FeatureMapping
from .provenance import BlockProvenance, UNRESOLVED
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


SOURCE_FIELDS = ("source_capture_id", "source_session_id", "source_sequence_id",
                 "source_start_row", "source_end_row")
EVIDENCE = Path(__file__).resolve().parents[2] / "data/processed/awid3_feature_fusion"


def check_csv(path, item, header, records=None):
    require(digest(path) == item["sha256"], "CSV_HASH")
    labels = Counter()
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f, strict=True)
        require(next(rows, None) == header, "CSV_HEADER")
        for index, row in enumerate(rows, 1):
            require(len(row) == len(header), "CSV_WIDTH")
            labels[row[-1]] += 1
            if records is not None:
                require(row[-1] in item["labels_valid_width"], "CSV_LABEL")
                record = dict(source_file=item["path"], csv_sha256=item["sha256"],
                              record_index=index, header_id=item["header_id"], label=row[-1],
                              provenance_status=UNRESOLVED, **dict.fromkeys(SOURCE_FIELDS))
                print(json.dumps(record, separators=(",", ":")), file=records)
    require(labels == item["labels_valid_width"] and sum(labels.values()) == item["parsed_records"],
            "CSV_COUNTS")
    require(digest(path) == item["sha256"], "CSV_CHANGED")


def normalize(root, csv_root, records=None):
    headers = metadata(root, "AWID3_CSV_HEADERS")["headers"]
    evidence = {x["path"]: x for x in metadata(root, "AWID3_CAPTURE_PROVENANCE")["files"]}
    inventory = metadata(root, "AWID3_CSV_INVENTORY")
    files = inventory["files"]
    require(len(files) == len(evidence) == len({x["path"] for x in files}) == 58, "CSV_INVENTORY")
    for key in ("size_bytes", "parsed_records", "valid_width", "malformed"):
        require(sum(x[key] for x in files) == inventory["totals"][key], "CSV_TOTAL")
    result = []
    for item in files:
        path = item["path"]
        info = evidence[path]
        require(info["header_id"] == item["header_id"] and info["status"] == "UNRESOLVED"
                and info["capture_id"] is None and info["session_id"] is None, "CSV_JOIN")
        header = headers[item["header_id"]]
        require(len(header) == 254 and header[-1] == "Label", "HEADER_CONTRACT")
        header_bytes = json.dumps(header, separators=(",", ":")).encode()
        require(hashlib.sha256(header_bytes).hexdigest() == item["header_id"], "HEADER_ID")
        require(item["columns"] == len(header)
                and item["parsed_records"] == item["valid_width"] + item["malformed"]
                and item["valid_width"] == sum(item["labels_valid_width"].values()),
                "CSV_METADATA")
        if not path.startswith("CSV/1.Deauth/"):
            continue
        require(item["malformed"] == 0, "CSV_MALFORMED")
        if csv_root:
            require((csv_root / path).stat().st_size == item["size_bytes"], "CSV_SIZE")
            check_csv(csv_root / path, item, header, records)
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
    require(size > 0 and size % 2 == 0 and count > 0 and len(values) == size * count * 17, "PKL_SHAPE")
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
            require(all(map(math.isfinite, features)), "PKL_NONFINITE")
            index = (block * (size // 2) + row) * 16
            if index < len(stream):
                require(stream[index:index + 16] == features, "FEATURE_OVERLAP")
            else:
                stream.extend(features)
    return stream, labels, transitions


def load_window(root, item, size, mapping):
    paths = list(root.rglob(Path(item["path"]).name))
    require(len(paths) == 1, "PKL_MISSING_OR_DUPLICATE")
    path = paths[0]
    require(digest(path) == item["sha256"], "PKL_HASH")
    decoded = read_numeric_pickle(path)
    require(digest(path) == item["sha256"], "PKL_CHANGED")
    require(list(decoded.shape) == item["shape"] and decoded.shape[1:] == (size, 17), "PKL_SHAPE")
    mapping.validate_columns(decoded.column_kinds)
    rows = decoded.shape[0] * size
    require(all(k["float"] == rows for k in decoded.column_kinds[:16])
            and decoded.column_kinds[16]["int"] == rows, "PKL_DTYPE")
    return stitch(decoded.values, size, decoded.shape[0])


def run(args, report, stage):
    matrix = metadata(args.handoff, "CSV_TO_PKL_EVIDENCE_MATRIX")
    mapping_bytes = (EVIDENCE / "feature_mapping.json").read_bytes()
    require(hashlib.sha256(mapping_bytes).hexdigest() == matrix["mapping_sha256"]
            and digest(EVIDENCE / "inventory.json") == matrix["data_inventory_sha256"], "DATA_HASH")
    mapping = FeatureMapping.from_dict(json.loads(mapping_bytes))
    report["mapping_sha256"] = matrix["mapping_sha256"]
    report["inventory_sha256"] = matrix["data_inventory_sha256"]
    if args.csv_root:
        report["csv_local"] = "INCOMPLETE"
        with (gzip.GzipFile(stage / "records.jsonl.gz", "xb", compresslevel=1, mtime=0) as raw,
              io.TextIOWrapper(raw, encoding="utf8", newline="\n") as records):
            report["csv"] = normalize(args.handoff, args.csv_root, records)
        report["csv_local"] = "VERIFIED_COPY"
    else:
        report["csv"] = normalize(args.handoff, None)
    baseline = None
    blocks = []
    report["windows"] = {}
    for size in (50, 100, 200):
        name = f"{size}_1_attack.pkl"
        item, = [x for x in matrix["pkl"] if Path(x["path"]).name == name]
        stream, labels, changes = load_window(args.pkl_root, item, size, mapping)
        count = item["shape"][0]
        require(item["adjacent_pairs"] == item["feature_half_overlap"] == count - 1
                and item["feature_and_label_half_overlap"] == count - 1 - len(changes), "OVERLAP_COUNTS")
        require(labels == item["labels_by_block"], "LABEL_COUNTS")
        if baseline is None:
            baseline = stream
        require(stream == baseline, "CROSS_SIZE_SEQUENCE")
        report["windows"][size] = dict(blocks=count, stride=size // 2, adjacent_matches=count - 1,
                                       labels=labels, label_change_indices=changes,
                                       sha256=item["sha256"], path=item["path"])
        for i in range(count):
            record = BlockProvenance(mapping.dataset, mapping.dataset_version, item["path"], size, i)
            blocks.append(dict(asdict(record), pkl_sha256=item["sha256"], dataset_id=mapping.dataset,
                               feature_mapping_version=mapping.mapping_version))
    report["aligned_feature_rows"] = len(baseline) // 16
    with (stage / "blocks.jsonl").open("x", encoding="utf8") as f:
        for block in blocks:
            print(json.dumps(block), file=f)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("handoff", "pkl-root", "csv-root", "out"):
        parser.add_argument("--" + flag, type=Path, required=flag != "csv-root")
    args = parser.parse_args()
    try:
        args.out.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error("OUTPUT_EXISTS")
    report = dict(matching_status="UNRESOLVED", missing_evidence=[
                      "axis_order", "author_parser", "missing_tokens", "multi_value", "encoding",
                      "conversion_dtype", "transform", "min_max_clipping", "constant_policy",
                      "sampling_order", "tie_break", "window_boundaries", "tail", "label_propagation_rules"],
                  g2="BLOCKED", lineage="UNRESOLVED", handoff_sha256=PINS,
                  tool_sha256=digest(Path(__file__)), error=None, candidate_count=None,
                  rejected_rows=None, csv_local="NOT_RUN", structural="INCOMPLETE",
                  matching=dict.fromkeys(("exact", "partial", "label", "row", "sequence", "block"), "NOT_RUN"))
    try:
        with tempfile.TemporaryDirectory(dir=args.out) as folder:
            stage = Path(folder)
            run(args, report, stage)
            for key in PINS:
                metadata(args.handoff, key)
            report["outputs_sha256"] = {p.name: digest(p) for p in sorted(stage.iterdir())}
            for path in list(stage.iterdir()):
                path.rename(args.out / path.name)
        report["structural"] = "PASS"
    except (ValueError, OSError, csv.Error) as exc:
        report["error"] = str(exc) if str(exc).isidentifier() and str(exc).isupper() else type(exc).__name__
        raise SystemExit(2) from None
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
