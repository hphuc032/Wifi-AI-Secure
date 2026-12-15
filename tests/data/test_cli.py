import hashlib
import json

import pytest

from src.data.cli import main


@pytest.mark.parametrize("command", ["inventory", "profile"])
def test_cli_writes_reproducible_json(tmp_path, command):
    source = tmp_path / "raw"
    source.mkdir()
    csv_path = source / "capture.csv"
    csv_path.write_bytes(b"frame.len,target\n42,elapsed_seconds\n42,elapsed_seconds\n")
    original = csv_path.read_bytes()
    outputs = [tmp_path / "first.json", tmp_path / "second.json"]
    for output in outputs:
        assert main([command, "--dataset-path", str(source), "--output", str(output),
                     "--source", "fixture", "--version", "example", "--omit-timing",
                     "--chunk-size", "1"]) == 0
    assert outputs[0].read_bytes() == outputs[1].read_bytes()
    result = json.loads(outputs[0].read_text(encoding="utf-8"))
    assert result["source"] == "fixture"
    assert result["version"] == "example"
    assert "elapsed_seconds" not in result
    entry = result["files"][0]
    assert entry["path"] == "capture.csv"
    assert (entry.get("csv") or entry)["row_count"] == 2
    if command == "inventory":
        assert entry["sha256"] == hashlib.sha256(original).hexdigest()
        assert "elapsed_seconds" not in entry["csv"]
    else:
        assert entry["duplicate_rows"] == 1
        assert result["label_totals"]["target"]["class_frequency"] == {"elapsed_seconds": 2}
    assert csv_path.read_bytes() == original


def test_cli_refuses_existing_output(tmp_path):
    source = tmp_path / "raw"
    source.mkdir()
    output = tmp_path / "inventory.json"
    output.write_text("existing", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(["inventory", "--dataset-path", str(source), "--output", str(output)])
    assert error.value.code == 2
    assert output.read_text(encoding="utf-8") == "existing"
