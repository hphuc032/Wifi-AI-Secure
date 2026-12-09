"""Run two reproducible synthetic-only Isolation Forest experiments."""
import argparse
import json
from random import Random

from src.training.isolation_forest import train_isolation_forest
from src.training.train import TrainingConfig
from src.training.validation import Split


def fixture(distance):
    config = TrainingConfig(("synthetic_a", "synthetic_b", "synthetic_c"),
                            ("fixture_baseline", "fixture_disturbed"), 42)
    normal, attack = config.class_order

    def split(seed, n_normal, n_attack):
        rng = Random(seed)
        labels = [normal] * n_normal + [attack] * n_attack
        rng.shuffle(labels)
        rows = tuple(tuple(rng.gauss(distance if label == attack else 0, 1)
                           for _ in config.feature_names) for label in labels)
        return Split(rows, tuple(labels), config.feature_names)

    return config, split(42, 180, 50), split(43, 100, 50)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git-sha", required=True)
    args = parser.parse_args()
    for name, distance in (("separated", 4.0), ("overlap", 1.25)):
        config, train, validation = fixture(distance)
        _, report = train_isolation_forest(
            config=config, train=train, validation=validation, normal_label=config.class_order[0],
            target_fpr=0.05, min_normal_support=50, git_sha=args.git_sha,
        )
        print(json.dumps({"fixture": name, **report}, allow_nan=False))


if __name__ == "__main__":
    main()
