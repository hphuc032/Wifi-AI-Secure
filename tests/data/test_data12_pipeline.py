import hashlib
import json
import shutil
from dataclasses import replace

import pytest

from src.data.cli import main
from src.data.feature_mapping import FeatureMapping, MappedFeature
from src.data.feature_schema import FeatureSchema
from src.data.pipeline import run_pipeline
from src.data.pipeline_config import load_config
from src.data.preprocessing import DataPreprocessor
from src.data.split_preprocessing import fit_train_state
from src.data.splitter import DatasetSplitter, SplitConfig, save_manifest
from test_safe_pickle import numeric_array_pickle
from test_splitter import fixture as split_fixture, mapping as split_mapping


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


@pytest.fixture
def release(tmp_path):
    root = tmp_path / "raw"
    root.mkdir()
    schema = FeatureSchema("1", "synthetic-csv", ("a", "b"), ("a",), ("b",),
                           dataset_version="v1", label_column="label", label_mapping={"ok": 0, "bad": 1})
    schema.save(tmp_path / "schema.json")
    state = tmp_path / "state.json"
    DataPreprocessor(schema).fit([{"a": 1, "b": "x"}, {"a": 3, "b": "y"}],
                                 fit_scope="EXPERIMENTAL").save(state)
    (root / "b.csv").write_text("a,b,label\n3,y,bad\nnot-a-number,x,ok\n", encoding="utf-8")
    (root / "a.csv").write_text("a,b,label\n1,x,ok\n1,x,ok\n,x,ok\n", encoding="utf-8")
    config = {
        "pipeline_version": "1.0",
        "dataset": {"source": schema.dataset_source, "version": "v1", "format": "csv",
                    "root": "raw", "label_column": "label"},
        "schema": {"path": "schema.json"},
        "processing": {"mode": "experimental", "chunk_size": 1, "invalid_numeric": "report"},
        "preprocessing": {"state_path": "state.json", "expected_sha256": sha(state)},
        "output": {"directory": "result", "format": "jsonl"},
    }
    return tmp_path, root, config


def run(release, name="result", chunk=None):
    directory, _, config = release
    path = directory / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return run_pipeline(load_config(path, output_dir=directory / name, chunk_size=chunk))


def test_csv_reproduces_content_across_destinations_and_batches(release, monkeypatch):
    directory, root, _ = release
    before = {path.name: sha(path) for path in root.iterdir()}

    def no_fit(*args, **kwargs):
        pytest.fail("pipeline attempted to fit")

    monkeypatch.setattr(DataPreprocessor, "fit", no_fit)
    first = run(release, "first")
    assert first["status"] == "SUCCESS", first
    assert first["rows"] == {"read": 5, "processed": 5, "rejected": 0, "written": 5}
    assert first["preprocessing"]["fit_scope"] == "EXPERIMENTAL"
    assert first["content_sha256"] == run(release, "second")["content_sha256"]
    for size in (1, 16, 256, 1024, 4096):
        report = run(release, f"chunk-{size}", size)
        assert report["outputs"] == first["outputs"]
        assert report["quality_counts"] == first["quality_counts"]
        if size != 1:
            assert report["configuration_sha256"] != first["configuration_sha256"]
            assert report["dataset"] == first["dataset"]
            assert report["content_sha256"] != first["content_sha256"]
    rows = [json.loads(row) for row in (directory / "first" / "processed.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[0]["feature_names"] == ["a", "b"]
    assert [row["y"] for row in rows[1:]] == [0, 0, 0, 1, 0]
    assert [row["source"]["source_file"] for row in rows[1:]] == ["a.csv"] * 3 + ["b.csv"] * 2
    assert [row["source"]["row_number"] for row in rows[1:]] == [2, 3, 4, 2, 3]
    assert first["quality_counts"]["duplicate_rows_within_files"] == 1
    assert first["quality_counts"]["transform_imputed"] == 2
    assert str(root) not in json.dumps(first)
    assert {path.name: sha(path) for path in root.iterdir()} == before
    assert sha(directory / "first" / "processed.jsonl") == first["outputs"]["processed.jsonl"]
    shutil.copytree(root, directory / "relocated")
    release[2]["dataset"]["root"] = "relocated"
    assert run(release, "relocated-output")["content_sha256"] == first["content_sha256"]


@pytest.mark.parametrize("change", ["edit", "add", "delete", "rename", "schema", "labels", "policy", "state"])
def test_changed_inputs_change_fingerprints(release, change):
    directory, root, config = release
    first = run(release, "before")
    schema = FeatureSchema.load(directory / "schema.json")
    if change == "edit":
        (root / "a.csv").write_text("a,b,label\n2,x,ok\n")
    elif change == "add":
        (root / "c.csv").write_bytes((root / "a.csv").read_bytes())
    elif change == "delete":
        (root / "a.csv").unlink()
    elif change == "rename":
        (root / "a.csv").rename(root / "z.csv")
    elif change in ("schema", "labels"):
        raw = schema.to_dict()
        if change == "schema":
            raw["schema_version"] = "2"
        else:
            raw["label_mapping"] = {"ok": 1, "bad": 0}
        FeatureSchema.from_dict(raw).save(directory / "schema.json")
    elif change == "policy":
        config["processing"]["strip_categories"] = True
    else:
        path = directory / "state.json"
        DataPreprocessor(schema).fit([{"a": 10, "b": "x"}, {"a": 3, "b": "y"}],
                                     fit_scope="EXPERIMENTAL").save(path)
        config["preprocessing"]["expected_sha256"] = sha(path)
    second = run(release, "after")
    assert second["content_sha256"] != first["content_sha256"]
    if change in ("edit", "add", "delete", "rename"):
        assert second["dataset"]["files"] != first["dataset"]["files"]
    else:
        assert second["configuration_sha256"] != first["configuration_sha256"]


@pytest.mark.parametrize(("condition", "stage", "status"), [
    ("empty", "inventory", "FAILED"), ("bad_csv", "profiling", "FAILED"),
    ("missing_schema", "schema", "BLOCKED"), ("bad_schema", "schema", "FAILED"),
    ("bad_state", "state", "FAILED"), ("wrong_state_hash", "state", "FAILED"),
    ("wrong_model", "state", "FAILED"), ("bad_late_label", "transformation", "FAILED"),
    ("bad_late_category", "transformation", "FAILED"),
    ("official", "schema", "BLOCKED"),
])
def test_failure_preserves_evidence_without_publishing_rows(release, condition, stage, status):
    directory, root, config = release
    if condition == "empty":
        for path in root.iterdir():
            path.unlink()
    elif condition == "bad_csv":
        (root / "b.csv").write_text("a,b,label\n3,y\n", encoding="utf-8")
    elif condition == "missing_schema":
        config["schema"]["path"] = None
    elif condition == "bad_schema":
        (directory / "schema.json").write_text("{")
    elif condition == "bad_state":
        path = directory / "state.json"
        path.write_text("{")
        config["preprocessing"]["expected_sha256"] = sha(path)
    elif condition == "wrong_state_hash":
        config["preprocessing"]["expected_sha256"] = "0" * 64
    elif condition == "wrong_model":
        config["preprocessing"]["model_feature_names"] = ["b", "a"]
    elif condition == "bad_late_label":
        (root / "b.csv").write_text("a,b,label\n3,y,unknown\n", encoding="utf-8")
    elif condition == "bad_late_category":
        (root / "b.csv").write_text('a,b,label\n3,y,bad\n2,"private\ncategory",ok\n', encoding="utf-8")
    else:
        config["processing"]["mode"] = "official"
    report = run(release)
    assert report["status"] == status and report["error"]["stage"] == stage
    assert (directory / "result" / "inventory.json").exists()
    assert not (directory / "result" / "processed.jsonl").exists()
    assert report["rows"]["written"] == 0
    assert not list(directory.glob(".data12-*"))
    if condition == "bad_csv":
        assert report["rows"]["rejected"] == 1
    if condition == "bad_late_label":
        assert report["rows"]["rejected"] == 1 and report["rows"]["processed"] == 3
        assert "b.csv:2" in report["error"]["message"]
    if condition == "bad_late_category":
        assert "b.csv:3" in report["error"]["message"]
        assert "private" not in report["error"]["message"]


def test_cli_dry_run_path_checks_and_nonzero_for_blocked(release):
    directory, root, config = release
    path = directory / "config.json"
    path.write_text(json.dumps(config))
    assert main(["pipeline", "--config", str(path), "--dry-run"]) == 0
    assert not (directory / "result").exists()
    for forbidden in (root / "output", directory):
        with pytest.raises(SystemExit) as error:
            main(["pipeline", "--config", str(path), "--output-dir", str(forbidden)])
        assert error.value.code == 2
    config["schema"]["path"] = None
    path.write_text(json.dumps(config))
    assert main(["pipeline", "--config", str(path)]) == 3
    config["dataset"]["root"] = "missing"
    path.write_text(json.dumps(config))
    with pytest.raises(SystemExit) as error:
        main(["pipeline", "--config", str(path), "--output-dir", str(directory / "retry")])
    assert error.value.code == 2


def test_inspect_without_schema_preserves_completed_evidence(release):
    directory, _, config = release
    config["schema"]["path"] = None
    config["processing"]["mode"] = "inspect"
    report = run(release)
    assert report["status"] == "INSPECTED"
    assert report["stages"]["schema"] == "NOT_RUN"
    assert (directory / "result" / "profile.json").exists()
    assert not (directory / "result" / "processed.jsonl").exists()


def test_official_mode_checks_train_state_against_manifest(release):
    directory, root, config = release
    mapping = split_mapping()
    mapping = replace(mapping, dataset_source="fixture-release",
                      features=(replace(mapping.features[0], original_name="fixture_field",
                                        verification_status="VERIFIED"),))
    mapping.save(directory / "mapping.json")
    schema = mapping.to_schema()
    schema.save(directory / "schema.json")
    splitter = DatasetSplitter(mapping, SplitConfig(minimum_overlap=2))
    blocks = split_fixture()
    split = directory / "split.json"
    state = directory / "approved.json"
    save_manifest(splitter.split(blocks), split)
    for item in root.iterdir():
        item.unlink()
    (root / "fresh.csv").write_text("feature,label\n3,0\n5,1\n", encoding="utf-8")
    config["dataset"].update(source=schema.dataset_source, label_column=schema.label_column)
    config["schema"].update(mapping_path="mapping.json", mapping_sha256=sha(directory / "mapping.json"))
    config["processing"]["mode"] = "official"
    config["preprocessing"].update(split_manifest="split.json")
    result = run(release, "before-fit")
    assert result["status"] == "BLOCKED" and result["error"]["stage"] == "state"
    fit_train_state(splitter, split, blocks, state)
    config["preprocessing"].update(state_path=state.name, expected_sha256=sha(state))
    result = run(release, "approved")
    assert result["status"] == "SUCCESS", result
    assert result["preprocessing"]["fit_scope"] == "TRAIN_ONLY"
    assert result["split_manifest"]["sha256"] == sha(split)
    tampered = read(split)
    tampered["feature_mapping_fingerprint"] = "0" * 64
    split.write_text(json.dumps(tampered), encoding="utf-8")
    result = run(release, "tampered")
    assert result["status"] == "FAILED" and result["error"]["stage"] == "state"
    assert not (directory / "tampered" / "processed.jsonl").exists()


def test_invalid_config_type(release):
    _, _, config = release
    config["processing"]["chunk_size"] = True
    with pytest.raises(ValueError, match="positive integer"):
        run(release)


def test_atomic_publish_failure_keeps_previous_output(release, monkeypatch):
    directory, _, _ = release
    first = run(release, "first")

    def fail(*args):
        raise OSError("synthetic rename failure")

    monkeypatch.setattr("src.data.pipeline.os.rename", fail)
    with pytest.raises(OSError, match="rename failure"):
        run(release, "second")
    assert not (directory / "second").exists()
    assert sha(directory / "first" / "processed.jsonl") == first["outputs"]["processed.jsonl"]
    assert not list(directory.glob(".data12-*"))


def test_source_change_then_restore_does_not_change_processed_bytes(release, monkeypatch):
    from src.data import pipeline

    directory, root, _ = release
    baseline = run(release, "baseline")
    source = root / "a.csv"
    original = source.read_bytes()
    batches = pipeline._batches

    def change_during_load(*args):
        source.write_bytes(original.replace(b"1,x,ok", b"9,x,ok"))
        try:
            yield from batches(*args)
        finally:
            source.write_bytes(original)

    monkeypatch.setattr(pipeline, "_batches", change_during_load)
    result = run(release, "repeat")
    assert result["status"] == "SUCCESS"
    assert result["content_sha256"] == baseline["content_sha256"]
    assert result["outputs"] == baseline["outputs"]
    assert source.read_bytes() == original
    assert not (directory / "repeat" / "source").exists()
    assert not list(directory.glob(".data12-*"))


@pytest.mark.parametrize("condition", ["valid", "corrupt", "truncated", "unknown_label", "wrong_mapping_hash"])
def test_safe_pkl_preserves_block_provenance(release, condition):
    directory, root, config = release
    for path in root.iterdir():
        path.unlink()
    path = root / "blocks.pkl"
    if condition == "corrupt":
        path.write_bytes(b"broken")
    elif condition == "unknown_label":
        path.write_bytes(numeric_array_pickle((2, 2, 2), [1.0, 0, 2.0, 0, 3.0, 5, 4.0, 5]))
        config["processing"]["chunk_size"] = 3
    else:
        data = numeric_array_pickle((1, 2, 2), [1.0, 0, 2.0, 0])
        path.write_bytes(data[:-8] if condition == "truncated" else data)
    mapping = FeatureMapping("fixture", "synthetic-pkl", "v1", "1", 1, 1, "label",
                             (MappedFeature(0, "f", "float64", "fixture"),),
                             {"0": 0}, {"0": "normal"}, "fixture")
    mapping.save(directory / "mapping.json")
    schema = mapping.to_schema()
    schema.save(directory / "schema.json")
    state = directory / "state.json"
    DataPreprocessor(schema).fit([{"f": 1}], fit_scope="EXPERIMENTAL").save(state)
    config["dataset"] = {"source": schema.dataset_source, "version": "v1", "format": "pkl",
                         "root": "raw", "label_axis": 1}
    config["schema"].update(mapping_path="mapping.json", mapping_sha256=sha(directory / "mapping.json"))
    if condition == "wrong_mapping_hash":
        config["schema"]["mapping_sha256"] = "0" * 64
    config["preprocessing"]["expected_sha256"] = sha(state)
    report = run(release)
    if condition in ("corrupt", "truncated"):
        assert report["status"] == "FAILED" and report["error"]["stage"] == "inventory"
        assert not (directory / "result" / "processed.jsonl").exists()
        return
    if condition == "wrong_mapping_hash":
        assert report["status"] == "FAILED" and report["error"]["stage"] == "schema"
        assert report["error"]["message"] == "Feature mapping checksum mismatch"
        assert not (directory / "result" / "processed.jsonl").exists()
        return
    if condition == "unknown_label":
        assert report["status"] == "FAILED" and report["error"]["stage"] == "loading"
        assert "blocks.pkl:3" in report["error"]["message"]
        assert report["rows"] == {"read": 3, "processed": 0, "rejected": 1, "written": 0}
        assert report["dataset"]["files"][0]["status"] == "FAILED"
        assert not (directory / "result" / "processed.jsonl").exists()
        return
    assert report["status"] == "SUCCESS", report
    rows = [json.loads(row) for row in (directory / "result" / "processed.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[1]["source"]["block"]["source_capture_id"] is None
    assert rows[2]["source"]["row_in_block"] == 2
    assert rows[2]["source"]["block"]["block_index"] == 0 and rows[2]["y"] == 0
    repeated = run(release, "same-config")
    assert sha(directory / "result" / "pipeline_manifest.json") == sha(directory / "same-config" / "pipeline_manifest.json")
    assert repeated["content_sha256"] == report["content_sha256"]
    for chunk in (1, 16, 256, 1024, 4096):
        result = run(release, f"chunk-{chunk}", chunk)
        assert result["status"] == "SUCCESS", result
        assert result["outputs"] == report["outputs"]
        for artifact, digest in result["outputs"].items():
            assert sha(directory / f"chunk-{chunk}" / artifact) == digest
        assert result["mapping"]["sha256"] == sha(directory / "mapping.json")
        assert result["preprocessing"]["sha256"] == sha(state)
