"""Random Forest adapter for ordered synthetic feature matrices."""
from dataclasses import asdict, dataclass
from typing import Literal

from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import NotFittedError

from src.training.validation import Split, names, numeric_row, require_sequence, validate_split


@dataclass(frozen=True)
class RandomForestConfig:
    n_estimators: int = 64
    max_depth: int | None = 12
    min_samples_leaf: int = 1
    class_weight: Literal["balanced", "balanced_subsample"] | None = None
    n_jobs: int = 1

    def __post_init__(self):
        for name, lower, upper in (
            ("n_estimators", 1, 256), ("min_samples_leaf", 1, None), ("n_jobs", 1, 4)
        ):
            value = getattr(self, name)
            if type(value) is not int or value < lower or (upper is not None and value > upper):
                raise ValueError(f"invalid {name}")
        if self.max_depth is not None and (
            type(self.max_depth) is not int or not 1 <= self.max_depth <= 32
        ):
            raise ValueError("max_depth must be None or an integer in [1, 32]")
        if self.class_weight not in (None, "balanced", "balanced_subsample"):
            raise ValueError("invalid class_weight")


class RandomForest:
    def __init__(self, feature_names, class_order, config: RandomForestConfig | None = None):
        self.feature_names = names(feature_names, "feature_names")
        self.class_order = names(class_order, "class_order")
        if len(self.class_order) < 2:
            raise ValueError("classification requires at least two classes")
        self.config = config if config is not None else RandomForestConfig()
        if not isinstance(self.config, RandomForestConfig):
            raise ValueError("config must be a RandomForestConfig")
        self._model = None
        self.fitted_seed: int | None = None

    def fit(self, features, labels, *, seed: int) -> None:
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("invalid seed")
        features, labels = validate_split(
            Split(features, labels, self.feature_names), self.feature_names, self.class_order
        )
        if set(labels) != set(self.class_order):
            raise ValueError("Train must cover every canonical class")
        model = RandomForestClassifier(random_state=seed, **asdict(self.config))
        model.fit(features, labels)
        self._model = model
        self.fitted_seed = seed

    def evaluation_provenance(self):
        return {
            "feature_names": list(self.feature_names), "class_order": list(self.class_order),
            "seed": self.fitted_seed, "model_name": "random_forest", "config": asdict(self.config),
        }

    def _prediction_input(self, features):
        if self._model is None:
            raise NotFittedError("fit RandomForest before prediction")
        rows = require_sequence(features, "features")
        if not rows:
            raise ValueError("features must not be empty")
        return tuple(numeric_row(row, len(self.feature_names), f"features[{i}]")
                     for i, row in enumerate(rows))

    def predict(self, features) -> tuple[str, ...]:
        rows = self._prediction_input(features)
        scores = self._canonical_scores(rows)
        return tuple(self.class_order[max(range(len(row)), key=row.__getitem__)] for row in scores)

    def _canonical_scores(self, rows):
        columns = {label: i for i, label in enumerate(self._model.classes_)}
        scores = self._model.predict_proba(rows)
        return tuple(tuple(float(row[columns[label]]) for label in self.class_order)
                     for row in scores)

    def predict_proba(self, features) -> tuple[tuple[float, ...], ...]:
        """Return uncalibrated score columns in canonical class order."""
        return self._canonical_scores(self._prediction_input(features))
