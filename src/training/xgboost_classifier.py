"""Fit a synthetic XGBoost model and evaluate only its Validation split."""
from collections.abc import Mapping
from importlib.metadata import version

from src.evaluation.classification import evaluate_validation
from src.models.xgboost_classifier import XGBoost, XGBoostConfig
from src.training.train import TrainingConfig, prepare_splits
from src.training.validation import Split, validate_git_sha


def train_xgboost(*, config: TrainingConfig, train: Split, validation: Split,
                  git_sha: str, normal_label: str, xgb_config: XGBoostConfig | None = None,
                  source_label_mapping: Mapping[str, int] | None = None):
    validate_git_sha(git_sha)
    x_train, y_train, x_valid, y_valid, metadata = prepare_splits(
        config=config, train=train, validation=validation
    )
    if normal_label not in config.class_order:
        raise ValueError("normal_label must belong to class_order")
    source = None
    if source_label_mapping is not None:
        if not isinstance(source_label_mapping, Mapping):
            raise ValueError("source_label_mapping must be a mapping")
        source = dict(source_label_mapping)
        if (set(source) != set(config.class_order)
                or any(type(code) is not int or code < 0 for code in source.values())
                or len(set(source.values())) != len(source)):
            raise ValueError("source_label_mapping requires unique nonnegative IDs for canonical labels")
    model = XGBoost(config.feature_names, config.class_order, xgb_config)
    model.fit(x_train, y_train, seed=config.seed)
    metadata.update(
        **model.evaluation_provenance(), model_kind="trained", git_sha=git_sha,
        label_mapping=model.model_label_mapping, source_label_mapping=source,
        dependencies={name: version(name) for name in ("xgboost", "scikit-learn", "numpy",
                                                        "scipy", "joblib", "threadpoolctl")},
    )
    return model, evaluate_validation(
        model=model, validation=Split(x_valid, y_valid, config.feature_names), metadata=metadata,
        normal_label=normal_label, score_predictor=model.predict_proba,
        score_class_order=config.class_order, score_kind="probability", prediction_rule="argmax",
    )
