"""CPU-only experimental driver. Run with python -m src.training.csv_pilot."""
import argparse
import os
import platform
import sys
from collections import Counter
from dataclasses import asdict
from importlib.metadata import version
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from src.evaluation.anomaly import select_threshold
from src.evaluation.classification import classification_metrics_batched
from src.models.csv_handoff import export, prepare, verify_package
from src.models.isolation_forest import IsolationForest, IsolationForestConfig
from src.models.random_forest import RandomForest, RandomForestConfig
from src.models.xgboost_classifier import XGBoost, XGBoostConfig
from src.training.csv_adapter import AI, BINARY, DATA_SHA, Dataset, check, dependency, fixture, git
from src.training.validation import Split
from src.training.conditional_xgb import Approved, DATA_PILOT


def peak_bytes():
    if sys.platform != "win32":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    import ctypes as ct
    fields = [("cb", ct.c_uint32), ("faults", ct.c_uint32)]
    class Counters(ct.Structure):
        _fields_ = fields + [(f"field{i}", ct.c_size_t) for i in range(8)]
    counters = Counters()
    counters.cb = ct.sizeof(counters)
    ok = ct.windll.psapi.GetProcessMemoryInfo(ct.c_void_p(-1), ct.byref(counters), counters.cb)
    return counters.field0 if ok else None


def labels(y, classes):
    return [classes[int(i > 0) if classes == BINARY else i] for i in y]


def fit_model(family, params, seed, names, classes, train, validation, policy, positive_weight=None):
    x, y = train
    if family == "if":
        check(set(y) == {"Normal"}, "Normal-only IF")
        model = IsolationForest(names, IsolationForestConfig(**params))
        model.fit(x, feature_names=names, seed=seed)
        scores = []
        for rows, truth in validation():
            normals = [row for row, label in zip(rows, truth, strict=True) if label == "Normal"]
            if normals:
                scores.extend(model.score(normals, feature_names=names))
                check(len(scores) <= policy["max_calibration"], "calibration bound exceeded")
        return model, select_threshold(scores, target_fpr=policy["target_fpr"],
                                       min_normal_support=policy["min_normal_support"])
    if family == "ff":
        from src.models.feedforward import FeedForward, FeedForwardConfig

        values = dict(params)
        if "hidden_layers" in values:
            values["hidden_layers"] = tuple(values["hidden_layers"])
        model = FeedForward(names, classes, FeedForwardConfig(**values))
        # Bounded early stopping view only. Evaluation always uses all Validation rows.
        pairs = (pair for rows, truth in validation() for pair in zip(rows, truth, strict=True))
        vx, vy = zip(*islice(pairs, 8192), strict=True)
        model.fit(Split(x, y, names), Split(vx, vy, names), seed=seed)
    else:
        adapter, config = {"rf": (RandomForest, RandomForestConfig),
                           "xgb": (XGBoost, XGBoostConfig)}[family]
        model = adapter(names, classes, config(**params))
        if positive_weight is None:
            model.fit(x, y, seed=seed)
        else:
            model.fit(x, y, seed=seed, sample_weight=[1.0 if s == "Normal" else positive_weight for s in y])
    return model, None


def experiment(view, folder, cfg, family, task, ablate, code):
    from src.data.awid3_csv_derived.transform import fit_train

    start = perf_counter()
    api = view.api
    seed = cfg["seed"]
    anomaly = family == "if"
    check(task in ("binary", "multiclass") and (not anomaly or task == "binary"), "task")
    classes = BINARY if task == "binary" else api.CLASSES
    x, y, selection = view.sample(seed, cfg["max_per_class"], normal_only=anomaly)
    if isinstance(view, Approved):
        check(family == "xgb", "unapproved model")
        state = view.state
        check(api.sha(state) == view.state_pin, "state changed")
    else:
        state = fit_train([(x, y)], names=api.ORDER, split="TRAIN", scope="SYNTHETIC",
                          selector="NORMAL_ONLY" if anomaly else "ALL", release_id=view.pin,
                          split_digest=view.split_pin, seed=seed, code_sha=code)
    pin = api.sha(state)
    z, names = prepare(api, x, state, pin, ablate=ablate)
    state_selection = selection
    if task == "binary" and not anomaly and not isinstance(view, Approved):
        # Samples already sorted by deterministic hash. Balance only the TRAIN view.
        indices = [np.flatnonzero(y == 0), np.flatnonzero(y != 0)]
        n = min(map(len, indices))
        check(n > 0, "binary TRAIN coverage")
        chosen = np.sort(np.concatenate([idx[:n] for idx in indices]))
        selection = api.digest([selection, chosen.tolist()])
        z, y = z[chosen], y[chosen]
    context = dict(state_selection=state_selection, family=family, task=task, ablate=ablate, code_sha=code, seed=seed,
                   dataset=view.pin, split=view.split_pin, selection=selection,
                   state_sha256=pin, train_sha256=api.decode(state)["train_sha256"],
                   dependencies={p: version(p) for p in ("numpy", "scikit-learn", "torch", "xgboost")},
                   data_commit=DATA_SHA, cap_per_original_class=cfg["max_per_class"],
                   training_support=dict(Counter(labels(y, classes))))

    if isinstance(view, Approved):
        context.update(view.provenance, state_code_sha=api.decode(state)["code_sha"])
        # Retain every capped minority example and balance aggregate target weight.
        if task == "binary":
            context["positive_weight"] = float((y == 0).sum() / (y != 0).sum())

    def batches():
        for raw, ids, _, roles in view.stream(cfg["batch_size"]):
            mask = roles == "VALIDATION"
            if mask.any():
                values, order = prepare(api, raw[mask], state, pin, ablate=ablate)
                check(order == names, "feature order")
                yield raw[mask], values, labels(ids[mask], classes)

    def validation():
        for _, values, truth in batches():
            yield values.tolist(), truth

    fitted = perf_counter()
    model, calibration = fit_model(family, cfg["models"][family], seed, names, classes,
                                   (z.tolist(), labels(y, classes)), validation, cfg["calibration"],
                                   context.get("positive_weight"))
    fit_seconds = perf_counter() - fitted
    context["parameters"] = asdict(model.config)
    elapsed = 0.0
    references = []

    def predictions():
        nonlocal elapsed
        for raw, prepared, truth in batches():
            if family == "xgb" and not ablate and sum(len(a) for a, _ in references) < 257:
                references.append((raw, prepared))
            rows = prepared.tolist()
            before = perf_counter()
            if anomaly:
                scores = model.score(rows, feature_names=names)
                predicted = [BINARY[int(score > calibration["threshold"])] for score in scores]
            else:
                predicted = model.predict(rows)
            elapsed += perf_counter() - before
            yield truth, predicted

    result = classification_metrics_batched(batches=predictions(), class_order=classes,
                                            normal_label="Normal", metadata=context)
    missing = [k for k, item in result["metrics"]["per_class"].items() if not item["support"]]
    report = dict(result=result, missing_validation=missing, comparable=not missing, calibration=calibration,
                  features=names, predict_ms_per_row=1000*elapsed/result["sample_count"],
                  fit_and_calibration_s=fit_seconds)
    if family == "xgb" and not ablate:
        raw, prepared = (np.concatenate(arrays)[:257] for arrays in zip(*references, strict=True))
        trusted = export(api, folder, model, state, context, raw, prepared)
        report.update(manifest_sha256=trusted, max_delta=verify_package(api, folder, trusted))
    else:
        (folder / "state.json").write_bytes(state)
    report.update(seconds=perf_counter()-start, peak_process_bytes=peak_bytes())
    (folder / "report.json").write_bytes(api.canonical(report))
    return report


def checksums(files):
    return "".join(f"{value}  {key}\n" for key, value in sorted(files.items())).encode()


def execute(view, out, cfg, code):
    """Atomic per-experiment checkpoints. Never resume across changed inputs."""
    api = view.api
    check(type(cfg["batch_size"]) is int and 1 <= cfg["batch_size"] <= 256, "batch size")
    env = {p: version(p) for p in ("numpy", "scikit-learn", "torch", "xgboost", "scipy")}
    identity = dict(config=cfg, ai=code, data=DATA_SHA, dataset=view.pin, split=view.split_pin,
                    dependencies=env, python=platform.python_version(), source="SYNTHETIC",
                    mode="EXPERIMENTAL")
    real = isinstance(view, Approved)
    if real:
        check(api.sha(view.state) == view.state_pin, "state drift")
        identity.update(view.provenance, data=DATA_PILOT, state_sha256=view.state_pin)
    out.mkdir(parents=True, exist_ok=True)
    run = out / "run.json"
    if run.exists():
        check(run.read_bytes() == api.canonical(identity), "checkpoint identity")
    else:
        check(not any(out.iterdir()), "nonempty destination")
        run.write_bytes(api.canonical(identity))
    summary = {}
    families = ("xgb",) if real else ("xgb", "rf", "ff", "if")
    for family in families:
        for ablate in ((False,) if real else (False, True)):
            for task in (("binary",) if family == "if" else ("binary", "multiclass")):
                name = f"{family}-{task}" + ("-without-type" if ablate else "")
                dest = out / name
                if not dest.exists():
                    with TemporaryDirectory(dir=out) as temp:
                        staging = Path(temp) / "package"
                        staging.mkdir()
                        experiment(view, staging, cfg, family, task, ablate, code)
                        sums = {p.name: api.file_sha(p) for p in staging.iterdir()}
                        (staging / "SHA256SUMS").write_bytes(checksums(sums))
                        staging.rename(dest)
                hashes = {p.name: api.file_sha(p) for p in dest.iterdir() if p.name != "SHA256SUMS"}
                check(checksums(hashes) == (dest / "SHA256SUMS").read_bytes(), "checkpoint checksum")
                report = api.decode((dest / "report.json").read_bytes())
                context = report["result"]["metadata"]
                check(context["family"] == family and context["task"] == task and context["ablate"] == ablate
                      and context["split"] == view.split_pin and context["code_sha"] == code
                      and context["state_sha256"] == hashes["state.json"], "checkpoint metadata")
                if real:
                    check(context["approval_sha256"] == view.owner_pin and context["dataset"] == view.pin
                          and hashes["state.json"] == view.state_pin and report["comparable"],
                          "approval checkpoint")
                if family == "xgb" and not ablate:
                    check(report["manifest_sha256"] == hashes["manifest.json"], "handoff pin")
                    if real:
                        verify_package(api, dest, report["manifest_sha256"])
                        print(name, report["manifest_sha256"], flush=True)
                if ablate:
                    base = summary[f"{family}-{task}"]
                    check(base["selection"] == context["selection"] and base["state"] == context["state_sha256"],
                          "ablation cohort changed")
                summary[name] = dict(selection=context["selection"], state=context["state_sha256"],
                                     comparable=report["comparable"], seconds=report["seconds"],
                                     macro_f1=report["result"]["metrics"]["macro_f1"],
                                     manifest_sha256=report.get("manifest_sha256"))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["synthetic", "real", "verify"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=AI / "docs/ai/m2.json")
    parser.add_argument("--trusted-sha")
    parser.add_argument("--approval", type=Path)
    args = parser.parse_args()
    api = dependency(Path(os.environ["WAVE2_ROOT"]))
    if args.mode == "verify":
        print("max delta", verify_package(api, args.out, args.trusted_sha))
        return
    if args.mode == "real" and not (args.approval and args.trusted_sha):
        parser.error("BLOCKED: no reviewed DATA decision")
    check(not git(AI, "status", "--porcelain"), "clean AI checkout required")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        cfg = api.decode(args.config.read_bytes())
        if args.mode == "real":
            try:
                view = Approved(api, args.approval.parent / "raw" if args.approval else None,
                                args.out, args.approval, args.trusted_sha, cfg)
                check(not args.out.resolve().is_relative_to(args.approval.resolve().parent),
                      "output must be separate from inputs")
            except (ValueError, OSError, KeyError, TypeError) as exc:
                parser.error(f"BLOCKED: {exc}")
        else:
            view = Dataset(api, *fixture(root, api), root)
        if args.mode == "real":
            args.out = args.out / "models"
        summary = execute(view, args.out, cfg, git(AI, "rev-parse", "HEAD"))
        output = api.canonical(summary)
        path = args.out / "comparison.json"
        if path.exists():
            check(path.read_bytes() == output, "summary checkpoint mismatch")
        else:
            path.write_bytes(output)
        print(api.sha(output), len(summary), "experiments", "EXPLORATORY" if args.mode == "real" else "SYNTHETIC")


if __name__ == "__main__":
    main()
