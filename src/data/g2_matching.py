"""Technical comparison primitives. No default producer transform or lineage inference."""
import csv
import hashlib
import io
import math
import tempfile
from itertools import islice

from .g2_pilot import require


def csv_batches(path, expected_sha256, header, chunk_size=1024):
    """Freeze and verify input before exposing logical records, including quoted newlines."""
    require(type(chunk_size) is int and chunk_size > 0, "CHUNK_SIZE")
    checksum = hashlib.sha256()
    with tempfile.TemporaryFile() as snapshot:
        with path.open("rb") as source:
            for part in iter(lambda: source.read(1024 * 1024), b""):
                checksum.update(part)
                snapshot.write(part)
        require(checksum.hexdigest() == expected_sha256, "CSV_HASH")
        snapshot.seek(0)
        with io.TextIOWrapper(snapshot, encoding="utf-8-sig", newline="") as text:
            rows = csv.reader(text, strict=True)
            require(next(rows, None) == list(header), "CSV_HEADER")
            indexed = enumerate(rows, 1)
            while batch := list(islice(indexed, chunk_size)):
                require(all(len(row) == len(header) for _, row in batch), "CSV_WIDTH")
                yield [(expected_sha256, index, row) for index, row in batch]


def compare_position(target, label, candidates, *, exhaustive=False):
    """Compare projected (source key, vector, propagated label) candidates at one offset."""
    def valid(values):
        return len(values) == 16 and all(type(v) in (float, int) and math.isfinite(v) for v in values)

    require(valid(target), "TARGET_VECTOR")
    best = -1
    ties = count = 0
    selected = mask = label_equal = None
    for key, vector, propagated in candidates:
        require(valid(vector) and key is not None, "CANDIDATE")
        count += 1
        equal = tuple(a == b for a, b in zip(target, vector, strict=True))
        score = sum(equal)
        if score > best:
            best, ties = score, 1
            selected, mask = key, equal
            label_equal = None if label is None or propagated is None else label == propagated
        elif score == best:
            ties += 1
    status = "UNRESOLVED"
    if exhaustive and best == 0:
        status = "NO_MATCH"
    elif exhaustive and ties == 1:
        status = "EXACT_MATCH" if best == 16 else "PARTIAL_MATCH"
    unique = status in ("EXACT_MATCH", "PARTIAL_MATCH")
    return dict(status=status, candidates=count, best_count=ties, source=selected if unique else None,
                feature_mask=mask if unique else None, label_equal=label_equal if unique else None)


def block_positions(size, index, stride, sequence_length):
    """Derived zero-based offsets only. Source row coordinates require a separate manifest."""
    require(all(type(v) is int for v in (size, index, stride, sequence_length))
            and 0 < stride <= size and index >= 0 and index * stride + size <= sequence_length,
            "BLOCK_BOUNDS")
    return range(index * stride, index * stride + size)
