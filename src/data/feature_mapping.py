"""Versioned positional mapping and Zenodo release evidence."""

import argparse
import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .feature_schema import FeatureSchema

ZENODO_SOURCE = "https://doi.org/10.5281/zenodo.17406710"
PAPER = "https://doi.org/10.1007/s10207-026-01224-2"
ZENODO_CLASSES = (
    "Normal", "Deauthentication", "Disassociation", "Reassociation",
    "Rogue access point", "KRACK", "Kr00k", "SSH brute force", "Botnet",
    "Malware", "SQL injection", "SSDP amplification", "Evil twin", "Website spoofing",
)


@dataclass(frozen=True)
class MappedFeature:
    index: int
    canonical_name: str
    dtype: str
    source: str
    original_name: str | None = None
    semantic_name: str | None = None
    description: str | None = None
    unit: str | None = None
    verification_status: str = "UNVERIFIED"
    position_status: str = "VERIFIED"
    storage_role: str = "numeric"
    observed_min: float | None = None
    observed_max: float | None = None
    missing_value_convention: str | None = None
    missing_count: int = 0
    constant: bool = False
    near_constant_block_sizes: tuple[int, ...] = ()
    observed_dtypes_by_file: tuple[str, ...] = ()
    file_count_by_scalar_signature: dict[str, int] = field(default_factory=dict)
    identifier_status: str = "UNVERIFIED"
    derived_field_status: str = "UNVERIFIED"

    def __post_init__(self):
        for field in ("near_constant_block_sizes", "observed_dtypes_by_file"):
            object.__setattr__(self, field, tuple(getattr(self, field)))
        if self.verification_status not in ("VERIFIED", "UNVERIFIED"):
            raise ValueError("Invalid semantic verification status")
        if self.verification_status == "VERIFIED" and not self.original_name:
            raise ValueError("A verified mapping requires an original name")
        if self.storage_role not in ("numeric", "categorical"):
            raise ValueError("Invalid feature storage role")
        object.__setattr__(self, "file_count_by_scalar_signature", dict(self.file_count_by_scalar_signature))


@dataclass(frozen=True)
class FeatureMapping:
    dataset: str
    dataset_source: str
    dataset_version: str
    mapping_version: str
    feature_count: int
    label_index: int
    label_name: str
    features: tuple[MappedFeature, ...]
    label_mapping: dict[str, int]
    class_names: dict[str, str]
    label_source: str
    inspected_file_count: int = 0

    def __post_init__(self):
        features = tuple(self.features)
        object.__setattr__(self, "features", features)
        object.__setattr__(self, "label_mapping", dict(self.label_mapping))
        object.__setattr__(self, "class_names", dict(self.class_names))
        if not 0 <= self.label_index <= self.feature_count:
            raise ValueError("Invalid label index")
        indices = tuple(index for index in range(self.feature_count + 1) if index != self.label_index)
        if not features or tuple(feature.index for feature in features) != indices:
            raise ValueError("Feature indices must cover every non-label axis in order")
        if set(self.label_mapping) != set(self.class_names):
            raise ValueError("Class names must cover all label values")
        self.to_schema()

    def to_schema(self):
        ordered = [feature.canonical_name for feature in self.features]
        inputs = ordered.copy()
        inputs.insert(self.label_index, self.label_name)
        return FeatureSchema(
            self.mapping_version, self.dataset_source, tuple(ordered),
            numeric_features=tuple(f.canonical_name for f in self.features if f.storage_role == "numeric"),
            categorical_features=tuple(f.canonical_name for f in self.features if f.storage_role == "categorical"),
            dataset_version=self.dataset_version, label_column=self.label_name,
            input_columns=tuple(inputs), label_mapping=self.label_mapping,
            verified=all(f.verification_status == "VERIFIED" for f in self.features),
            metadata={"dataset": self.dataset, "mapping_version": self.mapping_version},
        )

    def validate_columns(self, kinds_by_axis):
        if len(kinds_by_axis) != self.feature_count + 1:
            raise ValueError("PKL width differs from feature mapping")
        for feature in self.features:
            kinds = kinds_by_axis[feature.index]
            actual = {key for key in ("float", "int", "bool") if kinds.get(key)}
            expected = set(feature.observed_dtypes_by_file)
            signature = "+".join(sorted(actual)) or "missing"
            known_signatures = feature.file_count_by_scalar_signature
            if (known_signatures and signature not in known_signatures
                    or expected and not actual <= expected):
                raise ValueError(f"PKL dtype differs at feature index {feature.index}")

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, obj):
        fields = dict(obj)
        fields["features"] = tuple(MappedFeature(**item) for item in fields["features"])
        return cls(**fields)

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_bytes()))

    def save(self, path):
        with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(self.to_dict(), indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def build_zenodo_mapping(inventory, quality):
    """Build the positional contract from checksummed inventory and full profiling."""
    if any(item["dataset_source"] != ZENODO_SOURCE or item["dataset_version"] != "v1"
           for item in (inventory, quality)):
        raise ValueError("Expected Zenodo v1 inventory and profile")
    files = [item for item in inventory["files"] if item["format"] == "pkl"]
    profiled = {item["path"]: item for item in quality["files"]}
    if len(files) != 39 or set(profiled) != {item["path"] for item in files}:
        raise ValueError("Expected 39 matching PKL files")
    features = []
    label_index = 16  # Release-specific contract, independently checked below.
    width = 17
    groups = sorted(quality["groups"], key=lambda group: group["block_sequence_length"])
    if [group["block_sequence_length"] for group in groups] != [50, 100, 200]:
        raise ValueError("Missing Zenodo block configuration")
    for file in files:
        if (file["errors"] or file["shape"][-1] != width or file["label_axis"] != label_index
                or file["shape"] != profiled[file["path"]]["shape"]
                or [col["position"] for col in file["columns"]] != list(range(width))):
            raise ValueError(f"Unexpected PKL schema: {file['path']}")
        if file["columns"][label_index]["value_type_counts"]["int"] != file["row_count"]:
            raise ValueError("Expected an integer label in every row")
    codes = {str(code): code for code in range(len(ZENODO_CLASSES))}
    for group in groups:
        label = group["label"]
        if (label["axis"] != label_index or not label["sequence_constant"]
                or label["missing_rows"] or set(label["class_frequency_by_sequence"]) != set(codes)):
            raise ValueError("Unexpected Zenodo label distribution")
    for axis in range(width):
        if axis == label_index:
            continue
        declared = [file["columns"][axis]["value_type_counts"] for file in files]
        kinds = sorted({kind for counts in declared for kind in ("float", "int", "bool") if counts[kind]})
        signatures = Counter("+".join(kind for kind in ("bool", "float", "int") if counts[kind])
                             or "missing" for counts in declared)
        columns = [group["columns"][axis] for group in groups]
        features.append(MappedFeature(
            axis, f"feature_{axis:02d}", "float64" if kinds == ["float"] else "numeric",
            "Checksummed inventory and PKL profiles. Paper, page 7, §3.2 and Table 2 list the source fields without a serialized position key.",
            observed_min=min(col["min"] for col in columns),
            observed_max=max(col["max"] for col in columns),
            missing_count=sum(col["missing_count"] for col in columns),
            constant=all(col["unique_value_count"] == 1 and col["min"] == columns[0]["min"] for col in columns),
            near_constant_block_sizes=tuple(group["block_sequence_length"] for group, col in zip(groups, columns)
                                            if col["near_constant"]),
            observed_dtypes_by_file=tuple(kinds),
            file_count_by_scalar_signature=dict(sorted(signatures.items())),
        ))
    return FeatureMapping(
        "awid3_feature_fusion", ZENODO_SOURCE, "zenodo_v1", "1.0",
        width - 1, label_index, "axis_16", tuple(features), codes,
        dict(zip(codes, ZENODO_CLASSES)), f"{PAPER} §3.2 and Fig. 2", len(files),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("quality", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build_zenodo_mapping(json.loads(args.inventory.read_bytes()),
                         json.loads(args.quality.read_bytes())).save(args.output)


if __name__ == "__main__":
    main()
