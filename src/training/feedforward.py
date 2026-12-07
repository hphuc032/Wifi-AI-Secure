"""Train FeedForward and evaluate synthetic Validation using AI-04."""
from importlib.metadata import version
from time import perf_counter

from src.evaluation.classification import evaluate_validation
from src.models.feedforward import FeedForward, FeedForwardConfig
from src.training.train import TrainingConfig, prepare_splits
from src.training.validation import Split, validate_git_sha


def train_feedforward(*, config: TrainingConfig, train: Split, validation: Split, git_sha: str,
                      normal_label: str, network_config: FeedForwardConfig | None = None):
    validate_git_sha(git_sha)
    x_train, y_train, x_valid, y_valid, metadata = prepare_splits(
        config=config, train=train, validation=validation
    )
    if normal_label not in config.class_order:
        raise ValueError("normal_label must belong to class_order")
    train = Split(x_train, y_train, config.feature_names)
    validation = Split(x_valid, y_valid, config.feature_names)
    model = FeedForward(config.feature_names, config.class_order, network_config)
    start = perf_counter()
    model.fit(train, validation, seed=config.seed)
    metadata.update(
        **model.evaluation_provenance(), model_kind="trained", git_sha=git_sha,
        training=model.training_summary, fit_wall_ms=(perf_counter() - start) * 1000,
        dependencies={name: version(name) for name in ("torch", "numpy", "scipy", "scikit-learn")},
    )
    return model, evaluate_validation(
        model=model, validation=validation, metadata=metadata, normal_label=normal_label,
        score_predictor=model.predict_proba, score_class_order=config.class_order,
        score_kind="probability", prediction_rule="argmax",
    )
