"""Generate aligned synthetic splits and export independent evaluation tracks."""
import argparse
import json
from pathlib import Path
from random import Random
from statistics import mean, pstdev

from src.training.comparison import compare_validation
from src.training.train import TrainingConfig
from src.training.validation import Split


FIXTURES = {
    "separated": (3.5, (36, 96, 24), (28, 72, 20)),
    "overlap": (0.85, (36, 96, 24), (28, 72, 20)),
    "imbalanced": (0.85, (20, 144, 8), (16, 96, 8)),
}
TRACKS = {
    "multiclass_classification": ("accuracy", "macro_precision", "macro_recall", "macro_f1",
                                  "weighted_f1", "fpr", "roc_auc", "average_precision"),
    "binary_detection": ("precision", "recall", "f1", "fpr", "fnr", "roc_auc", "average_precision"),
}


def experiment_inputs(name, seed):
    distance, train_counts, validation_counts = FIXTURES[name]
    config = TrainingConfig(tuple(f"synthetic_{i}" for i in range(5)),
                            ("synthetic_attack_a", "synthetic_normal", "synthetic_attack_b"), seed)

    def generate(role, counts, offset):
        rng = Random(seed * 3 + offset)
        labels = [label for label, count in zip(config.class_order, counts, strict=True)
                  for _ in range(count)]
        rng.shuffle(labels)
        center = dict(zip(config.class_order, (-distance, 0, distance), strict=True))
        rows = tuple(tuple(rng.gauss(center[label], 1) for _ in config.feature_names)
                     for label in labels)
        return (Split(rows, tuple(labels), config.feature_names),
                tuple(f"{name}-{seed}-{role}-{i}" for i in range(len(rows))))

    train, train_ids = generate("train", train_counts, 0)
    validation, validation_ids = generate("validation", validation_counts, 1)
    return dict(config=config, train=train, validation=validation,
                normal_label=config.class_order[1], train_ids=train_ids,
                validation_ids=validation_ids, fixture_version=f"ai10-v1/{name}",
                target_fpr=0.05, min_normal_support=50)


def markdown(reports):
    lines = ["# AI-10 synthetic Validation", "",
             "Cells show mean ± population standard deviation across fixed seeds.", ""]
    for track, fields in TRACKS.items():
        lines += [f"## {track.replace('_', ' ').title()}", "",
                  "| Fixture | Model | " + " | ".join(fields) + " |",
                  "|---|---|" + "---:|" * len(fields)]
        for fixture in FIXTURES:
            runs = [r[track] for r in reports if r["fixture"] == fixture]
            if not runs:
                continue
            for model in runs[0]:
                values = [[run[model][field] for run in runs] for field in fields]
                cells = [f"{mean(column):.4f} ± {pstdev(column):.4f}"
                         if all(value is not None for value in column) else "Unavailable"
                         for column in values]
                lines.append(f"| {fixture} | {model} | " + " | ".join(cells) + " |")
        lines.append("")
    benchmarks = [(report, name, run["benchmark"]) for report in reports
                  for name, run in report["models"].items() if "benchmark" in run]
    if benchmarks:
        lines += ["## CPU batch benchmark", "",
                  "Predict-only milliseconds across 513 synthetic probe rows (256+256+1).", "",
                  "| Fixture | Seed | Model | Min | Median | Max | Max score delta |",
                  "|---|---:|---|---:|---:|---:|---:|"]
        for report, name, run in benchmarks:
            lines.append(f"| {report['fixture']} | {report['seed']} | {name} | "
                         f"{run['min_ms']:.3f} | {run['median_ms']:.3f} | {run['max_ms']:.3f} | "
                         f"{run['max_probability_delta']:.3g} |")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    parser.add_argument("--benchmark-repeats", type=int)
    args = parser.parse_args()
    if args.benchmark_repeats is not None and args.benchmark_repeats < 1:
        parser.error("--benchmark-repeats must be positive")
    reports = [
        {"fixture": fixture, "seed": seed, **compare_validation(git_sha=args.git_sha,
                                                 benchmark_repeats=args.benchmark_repeats,
                                                 **experiment_inputs(fixture, seed))}
        for fixture in FIXTURES for seed in (42, 73, 109)
    ]
    args.json.write_text(json.dumps(reports, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    args.markdown.write_text(markdown(reports), encoding="utf-8")


if __name__ == "__main__":
    main()
