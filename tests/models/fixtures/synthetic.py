"""Deterministic numeric fixtures for AI tests."""
from collections.abc import Sequence
from hashlib import sha256
import json
from random import Random

from src.models.base import Matrix
from src.training.train import TrainingConfig
from src.training.validation import Split, require_sequence

VERSION = "ai02-prototype-v1"


def check_split_isolation(splits: dict[str, Matrix], manifest: dict) -> None:
    seen_ids = set()
    seen_vectors = set()
    for name, matrix in splits.items():
        row_ids = manifest[name]["row_ids"]
        ids = set(row_ids)
        if len(row_ids) != len(matrix) or len(ids) != len(row_ids) or seen_ids & ids:
            raise ValueError(f"{name}: invalid or overlapping row IDs")
        vectors = set(matrix)
        if seen_vectors & vectors:
            raise ValueError(f"{name}: duplicate feature vector across splits")
        seen_ids.update(ids)
        seen_vectors.update(vectors)


def build_dataset(*, seed: int = 42, n_features: int = 3, n_classes: int = 3,
                  train_counts: Sequence[int] = (6, 3, 1),
                  valid_counts: Sequence[int] = (2, 1, 0),
                  test_counts: Sequence[int] = (1, 1, 1)) -> tuple[
                      Matrix, Matrix, Matrix, tuple[str, ...], tuple[str, ...],
                      tuple[str, ...], dict
                  ]:
    """Each split's counts are ordered by canonical class ID."""
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed must be an integer in [0, 2**32)")
    if type(n_features) is not int or n_features < 1:
        raise ValueError("n_features must be a positive integer")
    if type(n_classes) is not int or n_classes < 2:
        raise ValueError("n_classes must be an integer of at least two")

    features = [f"synthetic_feature_{i}" for i in range(n_features)]
    classes = [f"synthetic_class_{i}" for i in range(n_classes)]
    mapping = {label: index for index, label in enumerate(classes)}
    counts_by_split = {}
    for name, raw_counts in (("train", train_counts), ("valid", valid_counts),
                             ("test", test_counts)):
        counts = tuple(require_sequence(raw_counts, f"{name}_counts"))
        if len(counts) != n_classes or any(type(c) is not int or c < 0 for c in counts):
            raise ValueError(f"{name}: expected one nonnegative integer count per class")
        if not any(counts) or (name == "train" and not all(counts)):
            raise ValueError(f"{name}: empty split or missing required Train class")
        counts_by_split[name] = counts

    matrices, labels, manifest, distributions = {}, {}, {}, {}
    for index, (name, counts) in enumerate(counts_by_split.items()):
        split_seed = seed * 3 + index
        rng = Random(split_seed)
        class_ids = [i for i, count in enumerate(counts) for _ in range(count)]
        rng.shuffle(class_ids)
        # Separate class ranges for a simple mock signal. No row ID enters X.
        matrices[name] = tuple(
            tuple(class_id * 2 + rng.random() for _ in features) for class_id in class_ids
        )
        labels[name] = tuple(classes[class_id] for class_id in class_ids)
        manifest[name] = {
            "strategy": "independent_synthetic_generation",
            "seed": split_seed,
            "n_rows": len(class_ids),
            "row_ids": [f"synthetic-{seed}-{name}-{i}" for i in range(len(class_ids))],
        }
        distributions[name] = dict(zip(classes, counts))

    check_split_isolation(matrices, manifest)
    schema = {"feature_names": features, "class_order": classes, "label_mapping": mapping}
    canonical = json.dumps(schema, sort_keys=True, separators=(",", ":"), allow_nan=False)
    metadata = {
        **schema,
        "data_source": "synthetic",
        "fixture_version": VERSION,
        "generator_seed": seed,
        "n_features": n_features,
        "n_classes": n_classes,
        "split_manifest": manifest,
        "class_distribution": distributions,
        "schema_sha256": sha256(canonical.encode("utf-8")).hexdigest(),
        "input_file_ids": [],
        "preprocessing_version": None,
        "excluded_columns": [],
    }
    return (matrices["train"], matrices["valid"], matrices["test"],
            labels["train"], labels["valid"], labels["test"], metadata)


def training_inputs(dataset: tuple) -> tuple[TrainingConfig, Split, Split]:
    """Pass only the training seed, schema and Train/Validation data to AI-01."""
    x_train, x_valid, _, y_train, y_valid, _, metadata = dataset
    if metadata["data_source"] != "synthetic":
        raise ValueError("prototype expects synthetic data")
    config = TrainingConfig(metadata["feature_names"], metadata["class_order"],
                            metadata["generator_seed"])
    return (config, Split(x_train, y_train, config.feature_names),
            Split(x_valid, y_valid, config.feature_names))
