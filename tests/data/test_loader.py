from pathlib import Path

import pytest

from src.data.feature_schema import FeatureSchema
from src.data.loader import iter_csv_batches


SCHEMA = FeatureSchema("1", "synthetic", ("n", "cat"), ("n",), ("cat",),
                       dataset_version="fixture", label_column="target")


def test_chunk_order_unicode_provenance(tmp_path):
    sub = tmp_path / "nested"
    sub.mkdir()
    (sub / "b.CSV").write_text("n,cat,target\n3,z,B\n", encoding="utf-8-sig")
    (tmp_path / "a.csv").write_text('n,cat,target\n1,"đầu\ndòng",Tốt\n2,b,B\n', encoding="utf-8")
    batches = list(iter_csv_batches(tmp_path, SCHEMA, 1, capture_ids={"a.csv": "capture-a"}))
    records = [batch[0] for batch in batches]
    assert [record.provenance.source_file for record in records] == ["a.csv", "a.csv", "nested/b.CSV"]
    assert [record.provenance.row_number for record in records] == [2, 4, 2]
    assert records[0].values["target"] == "Tốt"
    assert records[0].provenance.capture_id == "capture-a"
    assert records[2].provenance.capture_id is None
    assert records[2].provenance.dataset_version == "fixture"


@pytest.mark.parametrize(("content", "message"), [
    (b"cat,n,target\nx,1,T\n", "order"),
    (b"n,n,target\n1,2,T\n", "duplicate"),
    (b"n,,target\n1,2,T\n", "blank"),
    (b"n,cat\n1,x\n", "Missing"),
    (b"n,cat,target,extra\n1,x,T,a\n", "unexpected"),
    (b"n,cat,target\n1,x\n", "fields"),
    (b'n,cat,target\n1,"unterminated\n', "unexpected end"),
    (b"n,cat,target\ninvalid,x,T\n", "numeric feature 'n'"),
    (b"n,cat,target\n1,\xff,T\n", "decode"),
])
def test_invalid_csv(tmp_path, content, message):
    path = tmp_path / "bad.csv"
    path.write_bytes(content)
    with pytest.raises(ValueError, match=f"bad.csv:.*{message}"):
        list(iter_csv_batches(path, SCHEMA))


def test_missing_and_empty(tmp_path):
    with pytest.raises(ValueError, match="No CSV"):
        list(iter_csv_batches(tmp_path))
    with pytest.raises(ValueError, match="Expected a CSV"):
        list(iter_csv_batches(tmp_path / "missing.csv"))


def test_alias_and_configured_encoding(tmp_path, monkeypatch):
    first = tmp_path / "a.csv"
    first.write_bytes("n,cat,target\n1,café,T\n".encode("latin-1"))
    alias = tmp_path / "b.csv"
    alias.write_bytes(first.read_bytes())
    original_stat = Path.stat

    def stat(path, *args, **kwargs):
        return original_stat(first if path == alias else path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat)
    batches = list(iter_csv_batches(tmp_path, SCHEMA, encoding="latin-1"))
    assert len(batches) == 1
    assert batches[0][0].values["cat"] == "café"


@pytest.mark.parametrize(("content", "message"), [
    (b"", "header"),
    (b"1,x,T\n", "Missing columns"),
    (b"n,cat,target\n1,x,T,extra\n", "Expected 3 fields, got 4"),
    (b"n,cat,target\nInfinity,x,T\n", "Invalid numeric"),
    (b"n,cat,target\n-1e309,x,T\n", "Invalid numeric"),
])
def test_empty_headerless_wide_and_nonfinite_csv(tmp_path, content, message):
    path = tmp_path / "edge.csv"
    path.write_bytes(content)
    with pytest.raises(ValueError, match=rf"^edge\.csv:[12]: .*{message}"):
        list(iter_csv_batches(path, SCHEMA))


def test_invalid_file_type_and_encoding_name(tmp_path):
    path = tmp_path / "metadata.txt"
    path.write_text("n,cat,target\n1,x,T\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Expected a CSV"):
        list(iter_csv_batches(path, SCHEMA))
    csv_path = path.rename(tmp_path / "named.csv")
    with pytest.raises(ValueError, match=r"^named\.csv:1: unknown encoding"):
        list(iter_csv_batches(csv_path, SCHEMA, encoding="not-a-real-encoding"))


@pytest.mark.parametrize(("bad", "message"), [
    ('2,"broken\n3,still broken\n', "unexpected end of data"),
    ("2,x,T,extra\n", "Expected 3 fields, got 4"),
])
def test_late_failure_releases_file_and_valid_file_can_be_read(tmp_path, monkeypatch, bad, message):
    first, second = tmp_path / "a.csv", tmp_path / "b.csv"
    first.write_text("n,cat,target\n1,x,T\n" + bad, encoding="utf-8")
    second.write_text("n,cat,target\n3,z,T\n", encoding="utf-8")
    handles = []
    original = Path.open

    def tracked(path, *args, **kwargs):
        handle = original(path, *args, **kwargs)
        handles.append(handle)
        return handle

    monkeypatch.setattr(Path, "open", tracked)
    stream = iter_csv_batches(tmp_path, SCHEMA, chunk_size=1)
    assert next(stream)[0].values["n"] == "1"
    with pytest.raises(ValueError, match=rf"^a\.csv:3: {message}") as failure:
        next(stream)
    assert str(tmp_path) not in str(failure.value)
    assert all(handle.closed for handle in handles)
    with pytest.raises(StopIteration):
        next(stream)
    assert list(iter_csv_batches(second, SCHEMA))[0][0].values["n"] == "3"
    assert all(handle.closed for handle in handles)

    stream = iter_csv_batches(second, SCHEMA, chunk_size=1)
    next(stream)
    assert not handles[-1].closed
    stream.close()
    assert handles[-1].closed


@pytest.mark.parametrize("chunk_size", [True, 1.5, "1"])
def test_chunk_size_requires_positive_integer(tmp_path, chunk_size):
    path = tmp_path / "valid.csv"
    path.write_text("n,cat,target\n1,x,T\n", encoding="utf-8")
    with pytest.raises(ValueError, match="positive integer"):
        list(iter_csv_batches(path, SCHEMA, chunk_size))
