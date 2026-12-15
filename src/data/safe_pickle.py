"""Restricted, non-executing reader for the project's NumPy object arrays.

This module deliberately does not use :mod:`pickle`'s object loader. It reads
the pickle opcode stream with :mod:`pickletools` and interprets only the small
protocol-4 grammar used by NumPy ``ndarray(dtype=object)`` files. No global is
imported or resolved, and no reducer is called.
"""

from __future__ import annotations

import math
import pickletools
import struct
from array import array
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_MAX_BYTES = 256 * 1024 * 1024
DEFAULT_MAX_ELEMENTS = 20_000_000
_MAX_COLUMNS = 100_000
_MAX_MEMO_ENTRIES = 4096
_MAX_STACK_ENTRIES = 8192
_MAX_APPEND_BATCH = 4096
_MARK = object()


class UnsafePickleError(ValueError):
    """The file is invalid or outside the restricted NumPy pickle grammar."""


@dataclass
class NumericPickle:
    """A decoded numeric object array with its original scalar type counts."""

    shape: tuple[int, ...]
    values: array
    column_kinds: list[dict[str, int]]
    metadata: dict[str, Any]


@dataclass(frozen=True)
class _Global:
    module: str
    name: str


@dataclass
class _DType:
    descriptor: str
    built: bool = False


@dataclass
class _NDArray:
    built: bool = False
    shape: tuple[int, ...] | None = None
    dtype: _DType | None = None
    payload: _PayloadList | None = None


@dataclass
class _PayloadList:
    shape: tuple[int, ...]
    values: array
    kinds: list[dict[str, int]]


def _shape(value: Any, max_elements: int) -> tuple[int, ...]:
    if not isinstance(value, tuple) or len(value) not in (2, 3):
        raise UnsafePickleError("Only 2D and 3D arrays are supported")
    if any(type(dimension) is not int or dimension <= 0 for dimension in value):
        raise UnsafePickleError("Array dimensions must be positive integers")
    count = math.prod(value)
    if count > max_elements:
        raise UnsafePickleError(f"Array has {count} elements; limit is {max_elements}")
    if value[-1] > _MAX_COLUMNS:
        raise UnsafePickleError(f"Column count exceeds the limit of {_MAX_COLUMNS}")
    return value


def _numeric(value: Any) -> tuple[float, str, bool]:
    if type(value) is bool:
        return float(value), "bool", False
    if type(value) is int:
        try:
            converted = float(value)
        except OverflowError as error:
            raise UnsafePickleError("Integer cannot be represented by a float64 buffer") from error
        if not math.isfinite(converted) or int(converted) != value:
            raise UnsafePickleError("Integer cannot be represented exactly by a float64 buffer")
        return converted, "int", False
    if type(value) is float:
        return value, "float", not math.isfinite(value)
    raise UnsafePickleError(f"Non-numeric object payload item: {type(value).__name__}")


def _tuple_from_stack(stack: list[Any], count: int) -> None:
    if len(stack) < count:
        raise UnsafePickleError("Malformed tuple opcode")
    values = tuple(stack[-count:]) if count else ()
    if count:
        del stack[-count:]
    stack.append(values)


def _find_mark(stack: list[Any]) -> int:
    for index in range(len(stack) - 1, -1, -1):
        if stack[index] is _MARK:
            return index
    raise UnsafePickleError("MARK without a matching container")


def _append_values(payload: _PayloadList, values: list[Any], max_elements: int) -> None:
    if len(values) > _MAX_APPEND_BATCH:
        raise UnsafePickleError(f"APPENDS batch exceeds the limit of {_MAX_APPEND_BATCH}")
    if len(payload.values) + len(values) > max_elements:
        raise UnsafePickleError("Payload exceeds the configured element limit")
    columns = payload.shape[-1]
    for value in values:
        converted, kind, nonfinite = _numeric(value)
        position = len(payload.values)
        payload.values.append(converted)
        counts = payload.kinds[position % columns]
        counts[kind] += 1
        if nonfinite:
            counts["nonfinite_float"] += 1


def _read_all(path: Path, max_bytes: int) -> bytes:
    try:
        with path.open("rb") as stream:
            data = stream.read(max_bytes + 1)
    except OSError:
        raise
    if len(data) > max_bytes:
        raise UnsafePickleError(f"Pickle exceeds the byte limit of {max_bytes}")
    if not data:
        raise UnsafePickleError("Pickle file is empty")
    return data


def read_numeric_pickle(
    path: str | Path,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_elements: int = DEFAULT_MAX_ELEMENTS,
) -> NumericPickle:
    """Decode a protocol-4 NumPy object ndarray without executing pickle code.

    The supported object is a 2D or 3D ``numpy.ndarray`` reconstructed with
    NumPy's ``_reconstruct`` and ``dtype('O8')``. Its payload must contain only
    bool, exactly representable integer, or float scalars. Numeric values are
    placed directly into a compact native ``array('d')`` buffer as they are
    encountered. The source bytes and decoded value count are bounded.
    """

    if max_bytes < 1 or max_elements < 1:
        raise ValueError("max_bytes and max_elements must be positive")
    source = Path(path)
    data = _read_all(source, max_bytes)
    stack: list[Any] = []
    memo: dict[int, Any] = {}
    opcode_counts: Counter[str] = Counter()
    globals_seen: set[str] = set()
    ndarray: _NDArray | None = None
    saw_proto = False
    saw_stop = False
    last_position = -1
    try:
        for opcode, argument, position in pickletools.genops(data):
            name = opcode.name
            opcode_counts[name] += 1
            last_position = position

            if name == "PROTO":
                if saw_proto or position != 0 or argument != 4:
                    raise UnsafePickleError("Only a single protocol-4 pickle is accepted")
                saw_proto = True
                continue
            if not saw_proto:
                raise UnsafePickleError("Pickle must begin with PROTO 4")
            if name == "FRAME":
                # FRAME is framing metadata only; pickletools never executes it.
                if argument > max_bytes or position + 9 + argument > len(data):
                    raise UnsafePickleError("Invalid or oversized pickle frame")
                continue
            if name in {"SHORT_BINUNICODE", "BINUNICODE"}:
                stack.append(argument)
            elif name in {"SHORT_BINBYTES", "BINBYTES"}:
                stack.append(argument)
            elif name == "BININT1" or name == "BININT2" or name == "BININT" or name in {"LONG1", "LONG4"}:
                stack.append(argument)
            elif name == "BINFLOAT":
                stack.append(argument)
            elif name == "NEWTRUE":
                stack.append(True)
            elif name == "NEWFALSE":
                stack.append(False)
            elif name == "NONE":
                stack.append(None)
            elif name == "MARK":
                stack.append(_MARK)
            elif name == "TUPLE":
                mark = _find_mark(stack)
                items = tuple(stack[mark + 1 :])
                del stack[mark:]
                stack.append(items)
            elif name == "TUPLE1":
                _tuple_from_stack(stack, 1)
            elif name == "TUPLE2":
                _tuple_from_stack(stack, 2)
            elif name == "TUPLE3":
                _tuple_from_stack(stack, 3)
            elif name == "STACK_GLOBAL":
                if len(stack) < 2:
                    raise UnsafePickleError("Malformed STACK_GLOBAL")
                global_name, module = stack.pop(), stack.pop()
                if type(module) is not str or type(global_name) is not str:
                    raise UnsafePickleError("Global module and name must be literal strings")
                allowed = {
                    ("numpy._core.multiarray", "_reconstruct"),
                    ("numpy.core.multiarray", "_reconstruct"),
                    ("numpy", "ndarray"),
                    ("numpy", "dtype"),
                }
                if (module, global_name) not in allowed:
                    raise UnsafePickleError(f"Global is not allowlisted: {module}.{global_name}")
                globals_seen.add(f"{module}.{global_name}")
                stack.append(_Global(module, global_name))
            elif name == "REDUCE":
                if len(stack) < 2:
                    raise UnsafePickleError("Malformed REDUCE")
                arguments, callable_symbol = stack.pop(), stack.pop()
                if not isinstance(arguments, tuple) or not isinstance(callable_symbol, _Global):
                    raise UnsafePickleError("REDUCE requires a known symbolic global and tuple")
                if callable_symbol.name == "_reconstruct" and callable_symbol.module in {
                    "numpy._core.multiarray", "numpy.core.multiarray"
                }:
                    if len(arguments) != 3:
                        raise UnsafePickleError("Invalid ndarray reconstruction arguments")
                    class_symbol, zero_shape, marker = arguments
                    if not (isinstance(class_symbol, _Global)
                            and (class_symbol.module, class_symbol.name) == ("numpy", "ndarray")
                            and zero_shape == (0,) and marker == b"b"):
                        raise UnsafePickleError("Invalid ndarray reconstruction arguments")
                    if ndarray is not None:
                        raise UnsafePickleError("Only one ndarray is accepted")
                    ndarray = _NDArray()
                    stack.append(ndarray)
                elif callable_symbol == _Global("numpy", "dtype"):
                    if arguments != ("O8", False, True):
                        raise UnsafePickleError("Only NumPy object dtype O8 is accepted")
                    stack.append(_DType("O8"))
                else:
                    raise UnsafePickleError("Reducer is not allowlisted")
            elif name == "BUILD":
                if len(stack) < 2:
                    raise UnsafePickleError("Malformed BUILD")
                state, target = stack.pop(), stack.pop()
                if isinstance(target, _DType):
                    expected = (3, "|", None, None, None, -1, -1, 63)
                    if state != expected or target.built:
                        raise UnsafePickleError("Invalid NumPy object dtype state")
                    target.built = True
                    stack.append(target)
                elif isinstance(target, _NDArray):
                    if (target.built or not isinstance(state, tuple) or len(state) != 5
                            or state[0] != 1 or type(state[3]) is not bool or state[3] is not False):
                        raise UnsafePickleError("Invalid ndarray state")
                    shape = _shape(state[1], max_elements)
                    dtype, payload = state[2], state[4]
                    if not isinstance(dtype, _DType) or not dtype.built or dtype.descriptor != "O8":
                        raise UnsafePickleError("Array dtype is not a validated O8 dtype")
                    if not isinstance(payload, _PayloadList) or payload.shape != shape:
                        raise UnsafePickleError("Array payload is missing or has a different shape")
                    expected_count = math.prod(shape)
                    if len(payload.values) != expected_count:
                        raise UnsafePickleError(
                            f"Payload has {len(payload.values)} values; shape requires {expected_count}"
                        )
                    target.built = True
                    target.shape = shape
                    target.dtype = dtype
                    target.payload = payload
                    stack.append(target)
                else:
                    raise UnsafePickleError("BUILD target is not an allowlisted NumPy object")
            elif name == "EMPTY_LIST":
                mark = _find_mark(stack)
                # The surrounding ndarray state is already on the stack before
                # its list payload is created: MARK, version, shape, dtype, bool.
                if (mark < 0 or len(stack) != mark + 5 or stack[mark + 1] != 1
                        or type(stack[mark + 3]) is not _DType or stack[mark + 4] is not False):
                    raise UnsafePickleError("List is not the ndarray's object payload")
                payload_shape = _shape(stack[mark + 2], max_elements)
                if stack[mark + 3].descriptor != "O8" or not stack[mark + 3].built:
                    raise UnsafePickleError("Array dtype is invalid or not fully validated")
                columns = payload_shape[-1]
                kinds = [{"bool": 0, "int": 0, "float": 0, "nonfinite_float": 0}
                         for _ in range(columns)]
                stack.append(_PayloadList(payload_shape, array("d"), kinds))
            elif name == "APPEND":
                if len(stack) < 2:
                    raise UnsafePickleError("Malformed APPEND")
                value, payload = stack.pop(), stack.pop()
                if not isinstance(payload, _PayloadList):
                    raise UnsafePickleError("APPEND target is not the object payload")
                _append_values(payload, [value], max_elements)
                stack.append(payload)
            elif name == "APPENDS":
                mark = _find_mark(stack)
                if mark == 0 or not isinstance(stack[mark - 1], _PayloadList):
                    raise UnsafePickleError("APPENDS target is not the object payload")
                payload = stack[mark - 1]
                batch = stack[mark + 1 :]
                del stack[mark:]
                _append_values(payload, batch, max_elements)
            elif name in {"MEMOIZE", "BINPUT", "LONG_BINPUT"}:
                if not stack:
                    raise UnsafePickleError("Memo write on an empty stack")
                if len(memo) >= _MAX_MEMO_ENTRIES:
                    raise UnsafePickleError("Pickle memo exceeds the entry limit")
                index = len(memo) if name == "MEMOIZE" else argument
                if type(index) is not int or index < 0 or index in memo:
                    raise UnsafePickleError("Invalid or duplicate memo index")
                memo[index] = stack[-1]
            elif name in {"BINGET", "LONG_BINGET"}:
                if type(argument) is not int or argument not in memo:
                    raise UnsafePickleError("Reference to an unknown memo entry")
                stack.append(memo[argument])
            elif name == "STOP":
                if (position + 1 != len(data) or len(stack) != 1
                        or not isinstance(stack[0], _NDArray) or not stack[0].built):
                    raise UnsafePickleError("STOP must end a complete single ndarray pickle")
                saw_stop = True
                break
            else:
                raise UnsafePickleError(f"Pickle opcode is not allowlisted: {name}")

            if len(stack) > _MAX_STACK_ENTRIES:
                raise UnsafePickleError("Pickle stack exceeds the entry limit")
    except UnsafePickleError:
        raise
    except Exception as error:
        # Parser/structural failures are reported without exposing any loaded object.
        raise UnsafePickleError(f"Malformed pickle opcode stream: {error}") from error

    if not saw_proto or not saw_stop or ndarray is None or ndarray.payload is None:
        raise UnsafePickleError("Pickle did not contain a complete supported ndarray")
    payload = ndarray.payload
    return NumericPickle(
        shape=ndarray.shape or (),
        values=payload.values,
        column_kinds=payload.kinds,
        metadata={
            "object_type": "numpy.ndarray",
            "dtype": "object",
            "dtype_descriptor": "O8",
            "protocol": 4,
            "source_bytes": len(data),
            "element_count": len(payload.values),
            "pointer_memory_bytes": len(payload.values) * struct.calcsize("P"),
            "globals": sorted(globals_seen),
            "opcode_counts": dict(sorted(opcode_counts.items())),
            "trailing_bytes": len(data) - last_position - 1,
        },
    )
