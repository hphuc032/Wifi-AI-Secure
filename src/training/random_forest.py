"""Run the real Random Forest only on synthetic Train and Validation."""
from dataclasses import asdict
from importlib.metadata import version

from src.evaluation.evaluate import evaluate
from src.models.random_forest import RandomForest, RandomForestConfig
from src.training.train import TrainingConfig, prepare_splits
from src.training.validation import Split, validate_git_sha


def train_random_forest(*, config: TrainingConfig, train: Split, validation: Split,
                        git_sha: str, forest_config: RandomForestConfig | None = None):
    validate_git_sha(git_sha)
    x_train, y_train, x_valid, y_valid, metadata = prepare_splits(
        config=config, train=train, validation=validation
    )
    model = RandomForest(config.feature_names, config.class_order, forest_config)
    model.fit(x_train, y_train, seed=config.seed)
    metadata.update(
        model_kind="trained", model_name="random_forest", git_sha=git_sha,
        config=asdict(model.config), class_order=list(config.class_order),
        label_mapping={label: i for i, label in enumerate(config.class_order)},
        dependencies={name: version(name) for name in ("scikit-learn", "numpy", "scipy",
                                                        "joblib", "threadpoolctl")},
    )
    report = evaluate(truth=y_valid, predictions=model.predict(x_valid),
                      class_order=config.class_order, metadata=metadata)
    return model, report
