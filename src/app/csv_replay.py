"""Bounded validation for offline CSV streams with explicitly supplied schemas."""

import csv
import re
from collections.abc import Iterator
from dataclasses import dataclass
from math import isfinite
from typing import BinaryIO, Literal


ColumnKind = Literal["float", "int"]
CsvSchema = tuple[tuple[str, ColumnKind], ...]
NumericRow = tuple[int | float, ...]
_INTEGER = re.compile(r"[+-]?[0-9]+")
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


@dataclass(frozen=True)
class CsvLimits:
    max_bytes: int = 1024 * 1024
    max_rows: int = 10_000
    max_columns: int = 32
    max_line_bytes: int = 16 * 1024
    batch_size: int = 256

    def __post_init__(self) -> None:
        if any(type(value) is not int or value < 1 for value in (
            self.max_bytes, self.max_rows, self.max_columns, self.max_line_bytes, self.batch_size
        )):
            raise ValueError("CSV limits must be positive integers")


class CsvValidationError(ValueError):
    """A diagnostic safe to display without the original CSV content."""


def iter_validated_csv_batches(
    stream: BinaryIO, schema: CsvSchema, *, limits: CsvLimits = CsvLimits()
) -> Iterator[tuple[NumericRow, ...]]:
    """Read from the current stream position, yielding validated rows in order."""
    names = tuple(name for name, _ in schema)
    if (
        not names or len(names) > limits.max_columns or len(set(names)) != len(names)
        or any(not name.strip() or "\n" in name or "\r" in name for name in names)
        or any(kind not in ("float", "int") for _, kind in schema)
    ):
        raise ValueError("Invalid explicit CSV schema")

    consumed_bytes = 0
    line_number = 0

    def read_record() -> list[str] | None:
        nonlocal consumed_bytes, line_number
        remaining = limits.max_bytes - consumed_bytes
        try:
            raw = stream.readline(min(remaining, limits.max_line_bytes) + 1)
        except OSError:
            raise CsvValidationError("Không đọc được tệp CSV.") from None
        if not raw:
            return None
        line_number += 1
        consumed_bytes += len(raw)
        if consumed_bytes > limits.max_bytes:
            raise CsvValidationError(f"Tệp CSV vượt giới hạn {limits.max_bytes} byte.")
        if len(raw) > limits.max_line_bytes:
            raise CsvValidationError(f"Dòng {line_number}: vượt giới hạn kích thước dòng.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise CsvValidationError(f"Dòng {line_number}: UTF-8 không hợp lệ.") from None
        try:
            fields = next(csv.reader([text], strict=True))
        except csv.Error:
            raise CsvValidationError(f"Dòng {line_number}: cú pháp CSV không hợp lệ.") from None
        if len(fields) > limits.max_columns:
            raise CsvValidationError(f"Dòng {line_number}: vượt giới hạn {limits.max_columns} cột.")
        return fields

    header = read_record()
    if not header:
        raise CsvValidationError("Tệp CSV không có header.")
    if len(set(header)) != len(header):
        raise CsvValidationError("Header CSV có cột trùng.")
    if set(header) != set(names):
        raise CsvValidationError("Header CSV thiếu hoặc thừa cột so với schema.")
    if tuple(header) != names:
        raise CsvValidationError("Thứ tự cột trong header CSV không đúng schema.")

    batch: list[NumericRow] = []
    row_count = 0
    while (fields := read_record()) is not None:
        if row_count >= limits.max_rows:
            raise CsvValidationError(f"Tệp CSV vượt giới hạn {limits.max_rows} hàng dữ liệu.")
        if len(fields) != len(schema):
            raise CsvValidationError(f"Dòng {line_number}: thiếu hoặc thừa cột dữ liệu.")
        row: list[int | float] = []
        for column_number, (field, (_, kind)) in enumerate(zip(fields, schema, strict=True), 1):
            try:
                if kind == "int" and _INTEGER.fullmatch(field):
                    value = int(field)
                elif kind == "float" and _DECIMAL.fullmatch(field):
                    value = float(field)
                    if not isfinite(value):
                        raise ValueError
                else:
                    raise ValueError
            except ValueError:
                raise CsvValidationError(
                    f"Dòng {line_number}, cột {column_number}: giá trị số không hợp lệ."
                ) from None
            row.append(value)
        batch.append(tuple(row))
        row_count += 1
        if len(batch) == limits.batch_size:
            yield tuple(batch)
            batch = []

    if not row_count:
        raise CsvValidationError("Tệp CSV không có hàng dữ liệu.")
    if batch:
        yield tuple(batch)
