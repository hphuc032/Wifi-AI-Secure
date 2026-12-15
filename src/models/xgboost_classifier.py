"""CPU XGBoost adapter with canonical string labels."""
from dataclasses import asdict, dataclass
from math import isclose, isfinite

from sklearn.exceptions import NotFittedError
from xgboost import XGBClassifier

from src.training.validation import Split, names, numeric_row, require_sequence, validate_split


@dataclass(frozen=True)
class XGBoostConfig:
    n_estimators: int = 64
    max_depth: int = 4
    learning_rate: float = 0.1
    subsample: float = 1.0
    colsample_bytree: float = 1.0
    reg_alpha: float = 0.0
    reg_lambda: float = 1.0
    n_jobs: int = 1

    def __post_init__(self):
        for name, maximum in (("n_estimators", 256), ("max_depth", 12), ("n_jobs", 4)):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError(f"{name} must be an integer in [1, {maximum}]")
        for name in ("learning_rate", "subsample", "colsample_bytree"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not 0 < value <= 1:
                raise ValueError(f"{name} must be in (0, 1]")
        for name in ("reg_alpha", "reg_lambda"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not 0 <= value <= 1e6 or not isfinite(value):
                raise ValueError(f"{name} must be finite and in [0, 1000000]")


class XGBoost:
    def __init__(self, feature_names, class_order, config: XGBoostConfig | None = None):
        self.feature_names = names(feature_names, "feature_names")
        self.class_order = names(class_order, "class_order")
        if len(self.class_order) < 2:
            raise ValueError("classification requires at least two classes")
        self.config = XGBoostConfig() if config is None else config
        if not isinstance(self.config, XGBoostConfig):
            raise ValueError("config must be an XGBoostConfig")
        self._model = None
        self.fitted_seed = None

    @property
    def model_label_mapping(self):
        return {label: index for index, label in enumerate(self.class_order)}

    def evaluation_provenance(self):
        return {
            "feature_names": list(self.feature_names), "class_order": list(self.class_order),
            "seed": self.fitted_seed, "model_name": "xgboost", "config": asdict(self.config),
            "model_label_mapping": self.model_label_mapping,
        }

    def fit(self, features, labels, *, seed, sample_weight=None):
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("invalid seed")
        rows, labels = validate_split(
            Split(features, labels, self.feature_names), self.feature_names, self.class_order
        )
        if set(labels) != set(self.class_order):
            raise ValueError("Train must cover every canonical class")
        mapping = self.model_label_mapping
        objective = ({"objective": "binary:logistic"} if len(mapping) == 2 else
                     {"objective": "multi:softprob", "num_class": len(mapping)})
        model = XGBClassifier(**asdict(self.config), **objective, random_state=seed,
                              tree_method="hist", device="cpu")
        kwargs = {}
        if sample_weight is not None:
            if len(sample_weight) != len(rows) or not all(
                    type(w) in (int, float) and isfinite(w) and w > 0 for w in sample_weight):
                raise ValueError("invalid TRAIN weights")
            kwargs["sample_weight"] = sample_weight
        model.fit(rows, [mapping[label] for label in labels], **kwargs)
        if tuple(model.classes_) != tuple(range(len(mapping))):
            raise ValueError("XGBoost class IDs differ from canonical model order")
        self._model = model
        self.fitted_seed = seed

    def predict_proba(self, features):
        if self._model is None:
            raise NotFittedError("fit XGBoost before prediction")
        rows = require_sequence(features, "features")
        if not rows:
            raise ValueError("features must not be empty")
        rows = tuple(numeric_row(row, len(self.feature_names), f"features[{i}]")
                     for i, row in enumerate(rows))
        scores = self._model.predict_proba(rows)
        if scores.shape != (len(rows), len(self.class_order)):
            raise ValueError("XGBoost probability shape differs from canonical schema")
        result = tuple(tuple(float(value) for value in row) for row in scores)
        for row in result:
            if any(not 0 <= value <= 1 for value in row) or not isclose(
                sum(row), 1.0, rel_tol=0, abs_tol=1e-6
            ):
                raise ValueError("XGBoost returned invalid probabilities")
        return result

    def predict(self, features):
        return tuple(self.class_order[max(range(len(row)), key=row.__getitem__)]
                     for row in self.predict_proba(features))
