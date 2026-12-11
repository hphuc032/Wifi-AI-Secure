"""Run dataset inspection from the repository root."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .inventory import DEFAULT_PATH, build_inventory
from .pickle_pipeline import build_pickle_inventory, build_pickle_profile
from .profiling import build_profile


def remove_timings(result):
    result.pop("elapsed_seconds", None)
    for entry in result["files"]:
        entry.pop("elapsed_seconds", None)
        if "csv" in entry:
            entry["csv"].pop("elapsed_seconds", None)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "pipeline":
        from .pipeline import main as pipeline_main

        return pipeline_main(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inventory", "profile", "pipeline"))
    parser.add_argument("--dataset-path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--format", choices=("csv", "pkl"), default="csv")
    parser.add_argument("--archive", type=Path, help="ZIP to verify against the PKL inventory.")
    parser.add_argument("--label-axis", type=int, help="Zero-based PKL label position established by the caller.")
    parser.add_argument("--chunk-size", type=int, default=4096)
    parser.add_argument("--encoding")
    parser.add_argument("--source")
    parser.add_argument("--version")
    parser.add_argument("--label-column", action="append", default=[])
    parser.add_argument("--scratch-dir", type=Path)
    parser.add_argument("--output", type=Path, help="New JSON file. Defaults to standard output.")
    parser.add_argument("--omit-timing", action="store_true", help="Omit elapsed times for reproducible JSON.")
    args = parser.parse_args(argv)
    if args.command == "pipeline":
        parser.error("Use pipeline before its options; run pipeline --help")
    if args.chunk_size < 1:
        parser.error("--chunk-size must be positive")
    if args.archive and (args.format != "pkl" or args.command != "inventory"):
        parser.error("--archive applies to PKL inventory")
    if args.label_axis is not None and (args.format != "pkl" or args.label_axis < 0):
        parser.error("--label-axis requires PKL format and a nonnegative position")
    if args.format == "pkl" and (args.encoding or args.label_column):
        parser.error("--encoding and --label-column apply to CSV")
    if args.command == "inventory" and (args.label_column or args.scratch_dir):
        parser.error("--label-column and --scratch-dir only apply to profile")
    if args.output and args.output.resolve().is_relative_to(args.dataset_path.resolve()):
        parser.error("--output must be outside the source dataset folder")
    if args.scratch_dir and args.scratch_dir.resolve().is_relative_to(args.dataset_path.resolve()):
        parser.error("--scratch-dir must be outside the source dataset folder")
    if args.output and (args.output.exists() or not args.output.parent.is_dir()):
        parser.error("--output must name a new file in an existing directory")
    options = dict(encoding=args.encoding, chunk_size=args.chunk_size,
                   source=args.source, version=args.version)
    try:
        if args.format == "pkl":
            pkl_options = dict(source=args.source, version=args.version, label_axis=args.label_axis)
            if args.command == "inventory":
                result = build_pickle_inventory(args.dataset_path, archive_path=args.archive, **pkl_options)
            else:
                result = build_pickle_profile(args.dataset_path, scratch_dir=args.scratch_dir, **pkl_options)
        elif args.command == "inventory":
            result = build_inventory(args.dataset_path, **options)
        else:
            result = build_profile(args.dataset_path, label_columns=tuple(args.label_column),
                                   scratch_dir=args.scratch_dir, **options)
        if args.omit_timing:
            remove_timings(result)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(result, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        else:
            print(json.dumps(result, indent=2))
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    if args.format == "pkl":
        archive = result.get("archive")
        return int(
            not result["groups"] or any(entry.get("errors") for entry in result["files"])
            or bool(archive and not archive["extracted_sha256_match"])
        )
    if not result["csv_count"]:
        print("No CSV files found in the dataset directory.", file=sys.stderr)
        return 1
    issues = any(entry.get("errors") or entry.get("malformed_rows")
                 or entry.get("csv", {}).get("errors") or entry.get("csv", {}).get("malformed_rows")
                 for entry in result["files"])
    return int(issues)


if __name__ == "__main__":
    raise SystemExit(main())
