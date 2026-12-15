"""Strict binary spans around the stdlib CSV parser, including multiline fields."""
import csv
import hashlib
from dataclasses import dataclass
from threading import Lock

from .source import HEADER, file_sha, require, safe, sha

LIMIT = 8 << 20
FIELD = 4 << 20
_LOCK = Lock()


@dataclass(frozen=True)
class Row:
    ordinal: int
    offset: int
    length: int
    checksum: str
    fields: list


def iter_records(root, source):
    """Exhaust inside staging. A late mismatch aborts promotion."""
    path = root / source.path
    require(safe(path).st_size == source.size and file_sha(path) == source.sha256, "source pin")
    running = hashlib.sha256()
    with path.open("rb") as stream:
        buf = bytearray()

        def lines():
            while True:
                line = stream.readline(LIMIT + 1 - len(buf))
                if not line:
                    return
                require(len(line) + len(buf) <= LIMIT, "record size")
                running.update(line)
                buf.extend(line)
                try:
                    text = line.decode("utf-8-sig" if stream.tell() == len(line) else "utf-8")
                except UnicodeError:
                    raise ValueError("invalid UTF-8") from None
                require("\ufeff" not in text and "\r" not in text.removesuffix("\r\n"), "encoding or EOL")
                yield text

        parser = csv.reader(lines(), strict=True)
        ordinal = -1
        while True:
            buf.clear()
            start = stream.tell()
            with _LOCK:
                old = csv.field_size_limit(FIELD)
                try:
                    fields = next(parser, None)
                except csv.Error:
                    raise ValueError("invalid CSV") from None
                finally:
                    csv.field_size_limit(old)
            if fields is None:
                break
            require(all(len(x.encode()) <= FIELD for x in fields), "field size")
            ordinal += 1
            if not ordinal:
                require(fields == HEADER, "header mismatch")
            else:
                yield Row(ordinal, start, len(buf), sha(buf), fields)
        require(ordinal == source.logical_records, "row count")
    require(running.hexdigest() == source.sha256 and file_sha(path) == source.sha256, "source changed")
