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
