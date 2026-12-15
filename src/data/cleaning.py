"""Clean individual batches without fitting statistics or mutating raw rows."""

from collections import Counter
from dataclasses import dataclass

from .feature_schema import FeatureSchema
from .loader import CsvRecord, Provenance
from .profiling import MISSING, value_kind
from .schemas import identifier_candidate


@dataclass(frozen=True)
class CleaningConfig:
    schema: FeatureSchema
    missing_tokens: tuple[str, ...] = ()
    strip_categories: bool = False
    duplicates: str = "keep"
    invalid_numeric: str = "report"

    def __post_init__(self):
        if self.duplicates not in {"keep", "drop", "error"}:
            raise ValueError("duplicates must be keep, drop or error")
        if self.invalid_numeric not in {"report", "error"}:
            raise ValueError("invalid_numeric must be report or error")


@dataclass(frozen=True)
class CleanRecord:
    features: dict[str, float | str | None]
    label: str | None
    provenance: Provenance


def quality_flags(name, counts, total, missing, invalid):
    present = sum(counts.values())
    distinct = len(counts)
    return {
        "constant": distinct == 1,
        "near_constant": distinct > 1 and max(counts.values()) / present >= 0.99,
        "high_cardinality": distinct >= 50 and distinct / present >= 0.95,
        "identifier_candidate": identifier_candidate(name),
        "high_missing": total > 0 and missing / total >= 0.5,
        "invalid_numeric": invalid > 0,
    }


def clean_batch(records, config: CleaningConfig):
    """Return cleaned feature records and raw-input statistics scoped to this batch."""
    schema = config.schema
    tokens = MISSING | {token.strip().casefold() for token in config.missing_tokens}
    missing, invalid, trimmed = Counter(), Counter(), Counter()
    counts = {name: Counter() for name in schema.feature_names}
    seen = set()
    cleaned = []
    input_count = duplicate_count = 0
    for record in records:
        input_count += 1
        raw = record.values
        location = f"{record.provenance.source_file}:{record.provenance.row_number}"
        try:
            schema.validate_columns(raw)
        except ValueError as error:
            raise ValueError(f"{location}: {error}") from error
        for name, value in raw.items():
            if not isinstance(value, str):
                raise ValueError(f"{location}: expected text in column {name!r}")
        key = tuple(raw.values())
        duplicate = key in seen
        duplicate_count += duplicate
        seen.add(key)
        if duplicate and config.duplicates == "error":
            raise ValueError(f"{location}: duplicate record")
        features = {}
        for name in schema.feature_names:
            value = raw[name]
            if not value.strip() or value.strip().casefold() in tokens:
                missing[name] += 1
                normalized = None
            elif name in schema.numeric_features:
                if value_kind(value) == "numeric":
                    normalized = float(value)
                else:
                    invalid[name] += 1
                    if config.invalid_numeric == "error":
                        raise ValueError(f"{location}: invalid numeric feature {name!r}")
                    normalized = None
            else:
                normalized = value.strip() if config.strip_categories else value
                trimmed[name] += normalized != value
            features[name] = normalized
            if normalized is not None:
                counts[name][normalized] += 1
        if not duplicate or config.duplicates != "drop":
            label = raw[schema.label_column] if schema.label_column is not None else None
            cleaned.append(CleanRecord(features, label, record.provenance))

    flags = {name: quality_flags(name, counts[name], input_count, missing[name], invalid[name])
             for name in schema.feature_names}
    return cleaned, {
        "rows_input": input_count,
        "rows_output": len(cleaned),
        "missing_count": sum(missing.values()),
        "invalid_numeric_count": sum(invalid.values()),
        "duplicate_count": duplicate_count,
        "missing_by_column": dict(missing),
        "invalid_by_column": dict(invalid),
        "columns_affected": [name for name in schema.feature_names
                             if missing[name] or invalid[name] or trimmed[name]],
        "columns_excluded": schema.to_dict()["excluded_columns"],
        "quality_flags": flags,
        "cleaning_actions": {"duplicates": config.duplicates, "invalid_numeric": config.invalid_numeric,
                             "stripped_values": sum(trimmed.values())},
    }
