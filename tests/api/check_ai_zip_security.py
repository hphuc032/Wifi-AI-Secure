"""Security probes for the fixed synthetic handoff. Never substitute the trust pin."""
from io import BytesIO
from contextlib import nullcontext
import os
from pathlib import Path
import stat
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest

import ai_handoff as adapter


@pytest.fixture(autouse=True)
def no_decode():
    with patch("src.models.model_artifact._decode_model") as decode:
        yield
        decode.assert_not_called()


@pytest.mark.parametrize("oversize", [True, False])
def test_reject_before_zip_parser(tmp_path, oversize):
    archive = tmp_path / "bad.zip"
    archive.write_bytes(b"x" * (1048577 if oversize else 32))
    with patch.object(adapter, "ZipFile") as parser, patch.object(
        Path, "open", wraps=archive.open
    ) as opened:
        with pytest.raises(ValueError, match="size" if oversize else "Untrusted"):
            adapter.receive(archive, tmp_path)
        parser.assert_not_called()
        if oversize:
            opened.assert_not_called()
    assert list(tmp_path.iterdir()) == [archive]


def test_archive_symlink_rejected_before_read(tmp_path):
    target = tmp_path / "target.zip"
    target.touch()
    link = tmp_path / "link.zip"
    try:
        link.symlink_to(target)
        metadata = nullcontext()
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        # Windows without Create symbolic links privilege. Only simulate lstat.
        print("WinError 1314: simulated symlink metadata")
        metadata = patch.object(Path, "lstat", return_value=os.stat_result(
            (stat.S_IFLNK | 0o777,) + (0,) * 9
        ))
    with metadata, patch.object(Path, "open") as opened, patch.object(adapter, "ZipFile") as parser:
        with pytest.raises(ValueError, match="Archive symlink"):
            adapter.receive(link, tmp_path)
        opened.assert_not_called()
        parser.assert_not_called()


def test_growth_after_stat(tmp_path):
    archive = tmp_path / "small.zip"
    archive.touch()
    with patch.object(Path, "open", return_value=BytesIO(b"x" * 1048577)):
        with pytest.raises(ValueError, match="grew"):
            adapter.receive(archive, tmp_path)


@pytest.mark.parametrize(("case", "message"), [
    ("extra", "Too many"),
    ("duplicate", "Duplicate"),
    ("other.txt", "Unexpected"),
    ("../manifest.json", "Unexpected"),
    (r"..\state.json", "Unexpected"),
    ("/mapping.json", "Unexpected"),
    ("C:/manifest.json", "Unexpected"),
    ("link", "Unsupported"),
    ("stored", "Unsupported"),
    ("individual", "Declared size"),
    ("aggregate", "Declared size"),
    ("missing", "Incomplete"),
    ("checksum", "checksum mismatch"),
])
def test_entry_policy(case, message):
    # Exercise the inner parser alone. Synthetic ZIPs never enter receive().
    buffer = BytesIO()
    names = sorted(adapter.NAMES)
    if case == "extra":
        names.append("extra")
    elif case == "missing":
        names.pop()
    elif case == "duplicate":
        names[-1] = names[0]
    elif message == "Unexpected":
        names[0] = case
    with ZipFile(buffer, "w") as writer:
        for i, name in enumerate(names):
            info = ZipInfo(name)
            info.compress_type = ZIP_STORED if case == "stored" else ZIP_DEFLATED
            info.external_attr = (stat.S_IFLNK if case == "link" else stat.S_IFREG) << 16
            size = 1048577 if case == "individual" and i == 0 else 1
            if case == "aggregate" and i < 4:
                size = 800000
            data = b"x" * size
            if name == "SHA256SUMS.txt" and case == "checksum":
                data = "".join("0" * 64 + "  " + n + "\n" for n in names if n != name).encode()
            if case == "duplicate" and i == len(names) - 1:
                with pytest.warns(UserWarning, match="Duplicate"):
                    writer.writestr(info, data)
            else:
                writer.writestr(info, data)
    with ZipFile(buffer) as reader, patch.object(reader, "open", wraps=reader.open) as opened:
        with pytest.raises(ValueError, match=message):
            adapter._read_entries(reader)
        if case != "checksum":
            opened.assert_not_called()


@pytest.mark.parametrize("case", ["individual", "aggregate", "short"])
def test_actual_stream_limits(case):
    # Simulate a decoder delivering more or fewer bytes than the central directory.
    entries = [ZipInfo(name) for name in sorted(adapter.NAMES)]
    for i, info in enumerate(entries):
        info.compress_type = ZIP_DEFLATED
        info.external_attr = stat.S_IFREG << 16
        info.file_size = 1048576 if case == "aggregate" and i < 3 else 0

    class Decoder:
        def infolist(self):
            return entries

        def open(self, info):
            if case == "individual":
                return BytesIO(b"x" * 1048577)
            return BytesIO(b"x" * (info.file_size or 1))

    with pytest.raises(ValueError, match="size mismatch" if case == "short" else "Expanded"):
        adapter._read_entries(Decoder())


def test_late_failure_preserves_existing_files(tmp_path):
    existing = tmp_path / "xgboost.model"
    existing.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        adapter.receive(Path(os.environ["APP_AI_ZIP"]), tmp_path)
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == b"keep"
