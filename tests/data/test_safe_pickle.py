import math
import hashlib
import json
import struct
import zipfile
from array import array

import pytest

from src.data.safe_pickle import UnsafePickleError, read_numeric_pickle
from src.data.cli import main
from src.data.cleaning import CleaningConfig, clean_batch
from src.data.feature_schema import FeatureSchema
from src.data.pickle_loader import iter_pickle_batches
from src.data.pickle_pipeline import build_pickle_inventory, build_pickle_profile
from src.data.preprocessing import DataPreprocessor


def _unicode(value):
    encoded = value.encode("utf-8")
    assert len(encoded) < 256
    return b"\x8c" + bytes([len(encoded)]) + encoded


def _integer(value):
    if 0 <= value <= 255:
        return b"K" + bytes([value])
    if -(2**31) <= value < 2**31:
        return b"J" + struct.pack("<i", value)
    size = max(1, (value.bit_length() + 8) // 8)
    encoded = value.to_bytes(size, byteorder="little", signed=True)
    assert len(encoded) < 256
    return b"\x8a" + bytes([len(encoded)]) + encoded


def _global(module, name):
    return _unicode(module) + _unicode(name) + b"\x93"


def numeric_array_pickle(shape, values):
    """Make the restricted protocol-4 NumPy object-array grammar by hand."""
    dims = b"(" + b"".join(_integer(size) for size in shape) + b"t"

    data = bytearray(b"\x80\x04")
    data += _unicode("numpy._core.multiarray") + b"\x94"
    data += _unicode("_reconstruct") + b"\x94\x93\x94"
    data += _unicode("numpy") + b"\x94"
    data += _unicode("ndarray") + b"\x94\x93\x94"
    data += b"K\x00\x85" + b"C\x01b" + b"\x87R\x94"
    data += b"(K\x01" + dims + b"\x94"
    data += b"h\x03" + _unicode("dtype") + b"\x94\x93\x94"
    data += _unicode("O8") + b"\x94\x89\x88\x87R\x94"
    data += b"(K\x03" + _unicode("|") + b"NNN"
    data += _integer(-1) + _integer(-1) + b"K?tb"
    data += b"\x89]"
    data += b"("
    for value in values:
        if type(value) is float:
            data += b"G" + struct.pack(">d", value)
        elif type(value) in (int, bool):
            data += _integer(int(value)) if type(value) is int else (b"\x88" if value else b"\x89")
        elif type(value) is str:
            data += _unicode(value)
        else:
            raise TypeError(type(value))
    data += b"etb."
    return bytes(data)


def read_fixture(tmp_path, payload, **options):
    path = tmp_path / "sample.pkl"
    path.write_bytes(payload)
    return read_numeric_pickle(path, **options)


def test_reads_3d_object_array_into_compact_buffer_and_tracks_original_kinds(tmp_path):
    result = read_fixture(tmp_path, numeric_array_pickle((2, 2, 3), [1.5, 2.5, 3, 4.5, 5.5, 6] * 2))

    assert result.shape == (2, 2, 3)
    assert isinstance(result.values, array)
    assert result.values.typecode == "d"
    assert list(result.values) == [1.5, 2.5, 3.0, 4.5, 5.5, 6.0] * 2
    assert result.column_kinds == [
        {"bool": 0, "int": 0, "float": 4, "nonfinite_float": 0},
        {"bool": 0, "int": 0, "float": 4, "nonfinite_float": 0},
        {"bool": 0, "int": 4, "float": 0, "nonfinite_float": 0},
    ]
    assert result.metadata["object_type"] == "numpy.ndarray"
    assert result.metadata["dtype_descriptor"] == "O8"
    assert result.metadata["protocol"] == 4
    assert result.metadata["pointer_memory_bytes"] == 2 * 2 * 3 * 8
    assert "numpy._core.multiarray._reconstruct" in result.metadata["globals"]


def test_reads_2d_array_tracks_integer_label_values_as_integers(tmp_path):
    result = read_fixture(tmp_path, numeric_array_pickle((2, 3), [0.1, 0.2, 0, 0.3, 0.4, 1]))

    assert result.shape == (2, 3)
    assert result.values[-2:] == array("d", [0.4, 1])
    assert result.column_kinds[-1]["int"] == 2
    assert result.column_kinds[-1]["float"] == 0


def test_counts_nonfinite_float_source_values(tmp_path):
    result = read_fixture(tmp_path, numeric_array_pickle((1, 3), [float("nan"), float("inf"), 1.0]))

    assert math.isnan(result.values[0])
    assert math.isinf(result.values[1])
    assert result.column_kinds[0]["nonfinite_float"] == 1
    assert result.column_kinds[1]["nonfinite_float"] == 1
    assert result.column_kinds[2]["float"] == 1


@pytest.mark.parametrize("payload", [b"", b"not a pickle", b"\x80\x04]"])
def test_rejects_empty_or_corrupt_files(tmp_path, payload):
    path = tmp_path / "bad.pkl"
    path.write_bytes(payload)
    with pytest.raises(UnsafePickleError):
        read_numeric_pickle(path)


def test_rejects_non_allowlisted_global_without_resolving_it(tmp_path):
    payload = numeric_array_pickle((1, 1), [1]).replace(
        _unicode("numpy._core.multiarray"), _unicode("malicious.module"), 1
    )
    with pytest.raises(UnsafePickleError, match="Global is not allowlisted"):
        read_fixture(tmp_path, payload)


def test_rejects_non_numeric_object_payload(tmp_path):
    with pytest.raises(UnsafePickleError, match="Non-numeric object payload"):
        read_fixture(tmp_path, numeric_array_pickle((1, 1), ["execute-me"]))


def test_rejects_trailing_bytes(tmp_path):
    with pytest.raises(UnsafePickleError, match="STOP must end"):
        read_fixture(tmp_path, numeric_array_pickle((1, 1), [1]) + b"extra")


@pytest.mark.parametrize("shape", [(0, 2), (1,), (1, 1, 1, 1)])
def test_rejects_empty_or_unsupported_dimensions(tmp_path, shape):
    with pytest.raises(UnsafePickleError):
        read_fixture(tmp_path, numeric_array_pickle(shape, []))


def test_rejects_shape_payload_mismatch(tmp_path):
    with pytest.raises(UnsafePickleError, match="shape requires"):
        read_fixture(tmp_path, numeric_array_pickle((2, 2), [1, 2, 3]))


def test_rejects_resource_limit_exceeding_shapes_and_files(tmp_path):
    payload = numeric_array_pickle((2, 2), [1, 2, 3, 4])
    with pytest.raises(UnsafePickleError, match="limit"):
        read_fixture(tmp_path, payload, max_elements=3)
    with pytest.raises(UnsafePickleError, match="byte limit"):
        read_fixture(tmp_path, payload, max_bytes=32)


def test_rejects_integer_that_would_lose_precision_in_float64(tmp_path):
    with pytest.raises(UnsafePickleError, match="represented exactly"):
        read_fixture(tmp_path, numeric_array_pickle((1, 1), [2**53 + 1]))


def test_rejects_executable_global_opcode(tmp_path):
    path = tmp_path / "bad.pkl"
    path.write_bytes(b"\x80\x04cos\nsystem\n.")
    with pytest.raises(UnsafePickleError, match="opcode is not allowlisted"):
        read_numeric_pickle(path)


def test_inventory_hashes_all_members_and_reports_corruption(tmp_path):
    root = tmp_path / "dataset"
    group = root / "blocks"
    group.mkdir(parents=True)
    data = numeric_array_pickle((1, 2, 2), [1.5, 0, 2.5, 0])
    (group / "one.pkl").write_bytes(data)
    (root / "empty.pkl").touch()
    (root / "bad.pkl").write_bytes(b"invalid")
    archive_path = tmp_path / "release.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        for path in root.rglob("*.pkl"):
            archive.write(path, path.relative_to(tmp_path).as_posix())
    result = build_pickle_inventory(root, label_axis=1, archive_path=archive_path)
    files = {item["path"]: item for item in result["files"]}
    entry = files["blocks/one.pkl"]
    assert result["file_count"] == 3
    assert result["archive"]["extracted_sha256_match"]
    assert entry["sha256"] == hashlib.sha256(data).hexdigest()
    assert (entry["object_type"], entry["rows"], entry["column_count"]) == ("numpy.ndarray", 2, 2)
    assert entry["feature_count"] == 1
    assert files["empty.pkl"]["errors"]
    assert files["bad.pkl"]["errors"]
    (group / "one.pkl").write_bytes(data[:-1] + b"!")
    assert not build_pickle_inventory(root, archive_path=archive_path)["archive"]["extracted_sha256_match"]


def test_profile_duplicate_metrics_labels_and_reproducible_cli(tmp_path):
    root = tmp_path / "dataset"
    a, b = root / "a", root / "b"
    for group in (a, b):
        group.mkdir(parents=True)
    payload = numeric_array_pickle((2, 2, 2), [1.5, 0, 1.5, 0, 2.5, 1, float("nan"), 1])
    (a / "one.pkl").write_bytes(payload)
    (a / "copy.pkl").write_bytes(payload)
    (b / "other.pkl").write_bytes(numeric_array_pickle((1, 2, 2), [1.5, 0, 2.5, 0]))
    outputs = [tmp_path / name for name in ("first.json", "second.json")]
    for output in outputs:
        assert main(["profile", "--format", "pkl", "--dataset-path", str(root),
                     "--label-axis", "1", "--omit-timing", "--output", str(output)]) == 0
    assert outputs[0].read_bytes() == outputs[1].read_bytes()
    result = json.loads(outputs[0].read_bytes())
    group = result["groups"][0]
    assert group["columns"][0]["median"] == 1.5
    assert group["missing_values"] == 2
    assert group["label"]["class_frequency_by_sequence"] == {"0": 2, "1": 2}
    assert group["label"]["class_percent_by_sequence"] == {"0": 50, "1": 50}
    assert group["duplicate_rows_within_files"] == 2
    assert group["rows_shared_with_other_files"] == 8
    assert result["summary"]["exact_multiset_overlap_by_group_pair"][0]["matched_row_occurrences"] == 1
    assert result["summary"]["near_duplicate_candidates"]["row_occurrences"] == 3


def test_reports_incompatible_shapes(tmp_path):
    (tmp_path / "one.pkl").write_bytes(numeric_array_pickle((1, 2), [1, 0]))
    (tmp_path / "two.pkl").write_bytes(numeric_array_pickle((1, 3), [1, 2, 0]))
    assert build_pickle_inventory(tmp_path)["groups"][0]["schema_consistent"] is False
    with pytest.raises(ValueError, match="Schema inconsistency"):
        build_pickle_profile(tmp_path)


def test_adapter_uses_existing_cleaning_and_preprocessing(tmp_path):
    path = tmp_path / "blocks.pkl"
    path.write_bytes(numeric_array_pickle((2, 2, 3), [1.5, 0, 2.5, 3.5, 0, 4.5] * 2))
    schema = FeatureSchema(
        "1", "synthetic test", ("axis_00", "axis_02"),
        numeric_features=("axis_00", "axis_02"), dataset_version="fixture",
        label_column="axis_01", input_columns=("axis_00", "axis_01", "axis_02"),
    )
    records = [row for batch in iter_pickle_batches(path, schema, chunk_size=3) for row in batch]
    assert records[2].provenance.block_number == 2
    assert records[2].provenance.row_in_block == 1
    assert records[2].provenance.source_file == path.name
    cleaned, report = clean_batch(records, CleaningConfig(schema))
    assert report["rows_output"] == 4
    assert cleaned[0].label == "0"
    features = [row.features for row in cleaned]
    preprocessor = DataPreprocessor(schema)
    preprocessor.fit(features)
    assert preprocessor.transform(features).matrix[0] == [1.5, 2.5]
