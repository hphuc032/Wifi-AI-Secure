"""Synthetic evidence only. No real files, models, split creation or fit."""
import hashlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from src.training import csv_approval as gate


@pytest.fixture
def proof(tmp_path, monkeypatch):
    from src.training.csv_adapter import dependency
    import os
    api = dependency(Path(os.environ["WAVE2_ROOT"]))
    # Test double for the read-only DATA interface, not a release builder.
    fake = SimpleNamespace(**{k: getattr(api, k) for k in
                           ("sha", "digest", "decode", "canonical", "CLASSES", "SPECIFICATION")})
    raw = tmp_path / "raw"
    raw.mkdir()
    dataset = api.sha(b"fixture")
    sid = api.sha(b"synthetic-source")
    source = {sid: {"logical_records": 6000}}
    manifest = dict(sources=source, snapshot=api.sha(b"fixture snapshot"))
    fake.verify_release = lambda folder, pin: manifest
    # Sparse fixture includes examples on both sides and both ends of the embargo.
    positions = [*range(1, 15), 3776, 3777, 5824, *range(5825, 5839)]
    roles = ["TRAIN"]*15 + ["EMBARGO"]*2 + ["VALIDATION"]*14
    rows = [dict(source=sid, ordinal=n, id=api.digest([sid, n]),
                 features_sha256=api.digest(["fixture", n])) for n in positions]
    x = np.array([[20+i, i, 1, i % 16, 0, 1, 0, 1, 1] for i in range(len(rows))], dtype="<f8")
    y = np.asarray([*range(14), 0, 0, 0, *range(14)], dtype="<i8")

    def batches(folder, pin, size):
        for n in range(0, len(rows), 7):
            yield x[n:n+7], y[n:n+7], rows[n:n+7]

    fake.iter_batches = batches
    assignments = b"".join(api.canonical([r["id"], part]) + b"\n"
                           for r, part in zip(rows, roles, strict=True))
    (tmp_path / "assignment.jsonl").write_bytes(assignments)
    train = hashlib.sha256(b"".join(a.tobytes() + b.tobytes()
                                    for a, b in zip(x[:15], y[:15], strict=True))).hexdigest()
    counts = dict.fromkeys(api.CLASSES, 1)
    split = dict(dataset=dataset, sequence=gate.SEQUENCE, assignments=api.sha(assignments),
                 train_sha256=train, partitions=list(gate.ROLES), ratio=[80, 20],
                 context=0, embargo=1024, ordering="SOURCE_ORDINAL", capture_independent=False,
                 ties_reviewed=True, regressions_reviewed=True,
                 chains=[dict(sources=[sid], boundary=4800)],
                 support=dict(TRAIN=dict(counts, Normal=2), VALIDATION=counts))
    state = dict(source=gate.SOURCE, fit_scope="TRAIN_ONLY", selector="ALL", code_sha="a"*40,
                 class_order=list(api.CLASSES), spec=api.SPECIFICATION, seed=42, train_sha256=train,
                 release_id=dataset, count=15, minimum=[20, 0], maximum=[34, 14],
                 constant=[False, False], pairs=list(range(16, 31)))
    leakage = dict(dataset=dataset, checks=dict.fromkeys(gate.CHECKS, "PASS"))
    cfg = {"seed": 42}
    owner = dict(data_commit=gate.DATA_SHA, sequence=gate.SEQUENCE, dataset=dataset,
                 config=api.digest(cfg), min_support=1, embargo=1024, scope="EXPLORATORY_ONLY",
                 grants=["WAVE2", "SEQUENCE", "TEMPORAL_80_20", "TRAIN_ONLY",
                         "XGB_BINARY", "XGB_MULTICLASS", "ABLATION"])
    sequence = {"selected": [{"source_id": sid, "counts": {"eligible": len(rows)}}]}
    monkeypatch.setattr(gate, "SEQUENCE", api.digest(sequence))
    owner["sequence"] = split["sequence"] = gate.SEQUENCE

    def save(name, value):
        payload = api.canonical(value)
        (tmp_path / (name + ".json")).write_bytes(payload)
        return api.sha(payload)

    def verify():
        monkeypatch.setattr(gate, "verify_sources", lambda a, m, s: None)
        save("sequence", sequence)
        owner["split"] = leakage["split"] = state["split_digest"] = save("split", split)
        owner["state"] = save("state", state)
        owner["leakage"] = save("leakage", leakage)
        pin = save("approval", owner)
        monkeypatch.setattr(gate, "OWNER_PINS", frozenset([pin]))
        return gate.verify_evidence(fake, tmp_path / "approval.json", pin, cfg, tmp_path)

    return SimpleNamespace(verify=verify, split=split, owner=owner, state=state,
                           leakage=leakage, rows=rows, y=y, x=x, api=api)


def test_stream_verification(proof):
    result = proof.verify()
    assert result["evaluation"] == "EXPLORATORY" and result["capture_independent"] is False
    assert result["partition_support"]["TRAIN"].total() == 15
    assert result["partition_support"]["VALIDATION"].total() == 14


@pytest.mark.parametrize("position,expected", [(3776, "TRAIN"), (3777, "EMBARGO"),
                                               (5824, "EMBARGO"), (5825, "VALIDATION")])
def test_width(position, expected):
    assert gate.role(position, 4800, 1024) == expected


@pytest.mark.parametrize("target,key,value", [
    ("owner", "scope", "OFFICIAL"), ("owner", "grants", []), ("owner", "min_support", 2),
    ("split", "partitions", ["TRAIN", "VALIDATION", "TEST"]), ("split", "context", 1024),
    ("split", "capture_independent", True), ("split", "ordering", "FILENAME"),
    ("split", "ties_reviewed", False), ("split", "regressions_reviewed", False),
    ("split", "ratio", [70, 30]), ("split", "assignments", "0"*64),
    ("split", "train_sha256", "0"*64), ("split", "embargo", 12),
    ("leakage", "checks", {}), ("state", "fit_scope", "ALL"),
    ("state", "source", "SYNTHETIC"), ("state", "selector", "NORMAL_ONLY"),
    ("state", "train_sha256", "0"*64), ("state", "maximum", [50, 30]),
    ("state", "count", 31), ("state", "class_order", ["Normal"]),
])
def test_semantics_even_if_pinned(proof, target, key, value):
    getattr(proof, target)[key] = value
    with pytest.raises(ValueError):
        proof.verify()


def test_missing_class(proof):
    proof.y[-1] = 0
    with pytest.raises(ValueError, match="Website_spoofing"):
        proof.verify()


def test_overlap(proof):
    proof.rows[-1]["features_sha256"] = proof.rows[0]["features_sha256"]
    with pytest.raises(ValueError, match="feature overlap"):
        proof.verify()


def test_boundary_shift(proof):
    proof.split["chains"][0]["boundary"] += 1
    with pytest.raises(ValueError, match="boundary"):
        proof.verify()


def test_id_reuse(proof):
    proof.rows[-1]["id"] = proof.rows[0]["id"]
    with pytest.raises(ValueError, match="assignment|unstable"):
        proof.verify()


def test_no_self_approval():
    assert gate.OWNER_PINS == frozenset()
    with pytest.raises(ValueError, match="owner pin"):
        gate.verify_evidence(None, Path("missing"), "0"*64, {}, None)


@pytest.mark.parametrize("change", ["none", "source", "pin", "scope", "counts", "schema"])
def test_identity_contract(proof, change, monkeypatch):
    from src.data.awid3_csv_derived.source import POLICY, RAW, SNAPSHOT

    api = proof.api
    evidence = []
    sources = {}
    for n in range(18):
        source = dict(path=f"CSV/fixture-{n}.csv", logical_records=2, size=12,
                      sha256=api.digest(["fixture", n]))
        key = api.digest([SNAPSHOT, source["path"], source["sha256"]])
        sources[key] = source.copy()
        evidence.append(dict(source, source_id=key))
    base = dict(snapshot=SNAPSHOT, inventory_sha256=RAW["source"]["manifest_sha256"],
                ledger_sha256=POLICY["ledger_sha256"])
    seq = dict(base, version="sequence-screen/v1", scope="PILOT", selected=evidence,
               counts={"raw": 36, "eligible": 36}, projection_support={"Normal": 36})
    release = dict(base, scope="SAMPLE", training_authorized=False, mode="RAW", status="NOT_OFFICIAL",
                   dataset="AWID3-CSV-DERIVED-v0.1.0", spec=api.SPECIFICATION, classes=list(api.CLASSES),
                   sources=sources, labels={"Normal": 36},
                   counts=dict(raw=36, eligible=36, missing=0, quarantined=0, invalid=0, range=0))
    # A consistent fixture with the former file count still fails the real inventory pin.
    with pytest.raises(ValueError, match="legacy sequence scope"):
        gate.verify_sources(api, release, seq)
    fixture = sorted([s["path"], s["sha256"], s["logical_records"]] for s in evidence)
    monkeypatch.setattr(gate, "LEGACY_SCOPE", api.digest(fixture))
    if change == "none":
        gate.verify_sources(api, release, seq)
        return
    if change == "source":
        sources[key]["path"] = "CSV/other.csv"
    elif change == "pin":
        release["ledger_sha256"] = "1"*64
    elif change == "scope":
        release["scope"] = "SYNTHETIC"
    elif change == "counts":
        release["counts"]["eligible"] = 32
    else:
        release["classes"].reverse()
    with pytest.raises(ValueError):
        gate.verify_sources(api, release, seq)
