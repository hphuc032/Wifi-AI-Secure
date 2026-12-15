from contextlib import contextmanager

import pytest

from src.data import pipeline
from test_data12_pipeline import read, release, run, sha


def test_schema_checksum_matches_bytes_used_during_transient_edit(release, monkeypatch):
    directory, _, _ = release
    schema = directory / "schema.json"
    original = schema.read_bytes()
    baseline = run(release, "baseline")
    profile = pipeline._profile
    transform = pipeline._transformer

    def edit_after_snapshot(*args):
        result = profile(*args)
        schema.write_bytes(original + b"\n ")
        return result

    def restore_before_transform(*args):
        schema.write_bytes(original)
        return transform(*args)

    monkeypatch.setattr(pipeline, "_profile", edit_after_snapshot)
    monkeypatch.setattr(pipeline, "_transformer", restore_before_transform)
    repeated = run(release, "repeated")
    assert repeated["status"] == "SUCCESS", repeated
    assert repeated["schema"]["sha256"] == sha(schema)
    assert repeated["content_sha256"] == baseline["content_sha256"]


@pytest.mark.parametrize("batch_number", [1, 3, 5])
def test_batch_failure_closes_loader_and_allows_retry(release, monkeypatch, batch_number):
    directory, root, _ = release
    originals = {path.name: sha(path) for path in root.iterdir()}
    batches = pipeline._batches
    clean = pipeline.clean_batch
    closed = False
    seen = 0

    def track_loader(*args):
        nonlocal closed
        try:
            yield from batches(*args)
        finally:
            closed = True

    def fail_batch(*args):
        nonlocal seen
        seen += 1
        if seen == batch_number:
            raise ValueError("injected batch failure")
        return clean(*args)

    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "_batches", track_loader)
        patch.setattr(pipeline, "clean_batch", fail_batch)
        failed = run(release, "failed")
    assert closed
    assert failed["error"] == {"stage": "cleaning", "message": "injected batch failure"}
    assert failed["rows"] == {"read": batch_number, "processed": batch_number - 1, "rejected": 1, "written": 0}
    assert read(directory / "failed" / "pipeline_manifest.json")["error"] == failed["error"]
    assert not (directory / "failed" / "processed.jsonl").exists()
    assert not list(directory.glob(".data12-*"))
    assert {path.name: sha(path) for path in root.iterdir()} == originals
    assert run(release, "retry")["status"] == "SUCCESS"


@pytest.mark.parametrize("change", ["delete", "edit"])
def test_source_change_aborts_publication_then_allows_retry(release, monkeypatch, change):
    directory, root, _ = release
    source = root / "b.csv"
    original = source.read_bytes()
    process = pipeline._process

    def mutate_after_processing(*args):
        process(*args)
        if change == "delete":
            source.unlink()
        else:
            source.write_bytes(original + b"1,x,ok\n")

    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "_process", mutate_after_processing)
        failed = run(release, "failed")
    assert failed["status"] == "FAILED"
    assert failed["error"] == {"stage": "validation", "message": "Source files changed during pipeline execution"}
    assert failed["rows"]["written"] == 0
    assert not (directory / "failed" / "processed.jsonl").exists()
    source.write_bytes(original)
    assert run(release, "retry")["status"] == "SUCCESS"


def test_write_failure_does_not_publish_rows_and_retry_succeeds(release, monkeypatch):
    directory, _, _ = release
    open_file = type(directory).open
    writes = 0

    @contextmanager
    def partial_writer(handle):
        class FailAfterFirstRow:
            def write(self, value):
                nonlocal writes
                if writes == 2:
                    raise OSError("injected output write failure")
                writes += 1
                return handle.write(value)

        with handle:
            yield FailAfterFirstRow()

    def fail_output(path, *args, **kwargs):
        handle = open_file(path, *args, **kwargs)
        if path.name == "processed.jsonl" and args == ("x",):
            return partial_writer(handle)
        return handle

    with monkeypatch.context() as patch:
        patch.setattr(type(directory), "open", fail_output)
        failed = run(release, "failed")
    assert failed["status"] == "FAILED"
    assert writes == 2
    assert failed["error"] == {"stage": "output", "message": "injected output write failure"}
    assert failed["rows"]["written"] == 0
    assert not (directory / "failed" / "processed.jsonl").exists()
    assert not list(directory.glob(".data12-*"))
    assert run(release, "retry")["status"] == "SUCCESS"


def test_staged_output_is_unchanged_when_destination_exists(release):
    directory, _, _ = release
    before = run(release)
    with pytest.raises(ValueError, match="Output directory already exists"):
        run(release)
    assert before["content_sha256"] == read(directory / "result" / "pipeline_manifest.json")["content_sha256"]
    assert sha(directory / "result" / "processed.jsonl") == before["outputs"]["processed.jsonl"]


@pytest.mark.parametrize(("content", "stage"), [
    ("a,unexpected,label\n1,x,ok\n", "schema"),
    ("a,b,label\n1,x\n", "profiling"),
    ("a,b,label\n1,x,ok,extra\n", "profiling"),
])
def test_malformed_csv_is_attributed_and_retry_succeeds(release, content, stage):
    directory, root, _ = release
    source = root / "a.csv"
    original = source.read_bytes()
    source.write_text(content, encoding="utf-8")
    failed = run(release, "failed")
    assert failed["status"] == "FAILED"
    assert failed["error"]["stage"] == stage
    if stage == "profiling":
        assert failed["rows"]["rejected"] == 1
    else:
        assert "a.csv:1" in failed["error"]["message"]
    assert not (directory / "failed" / "processed.jsonl").exists()
    source.write_bytes(original)
    assert run(release, "retry")["status"] == "SUCCESS"
