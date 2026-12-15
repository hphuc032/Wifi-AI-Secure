"""AI-01 orchestration for synthetic data and injected test doubles."""
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from src.evaluation.evaluate import evaluate
from src.models.base import Classifier
from src.training.validation import Split, names, validate_split

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TrainingConfig:
    feature_names: Sequence[str]
    class_order: Sequence[str]
    seed: int

    def __post_init__(self) -> None:
        if type(self.seed) is not int or not 0 <= self.seed < 2**32:
            raise ValueError("seed must be an integer in [0, 2**32)")
        object.__setattr__(self, "feature_names", names(self.feature_names, "feature_names"))
        object.__setattr__(self, "class_order", names(self.class_order, "class_order"))
        if len(self.class_order) < 2:
            raise ValueError("classification requires at least two classes")


def train_and_validate(*, config: TrainingConfig, train: Split, validation: Split,
                       mock_factory: Callable[[], Classifier]) -> dict:
    """Validate both splits before fitting. The interface has no Test input."""
    x_train, y_train, x_validation, y_validation, metadata = prepare_splits(
        config=config, train=train, validation=validation
    )
    metadata["model_kind"] = "mock"
    logger.info("Fitting synthetic mock with %d training rows", len(x_train))
    model = mock_factory()
    model.fit(x_train, y_train, seed=config.seed)
    logger.info("Validating synthetic mock on %d rows", len(x_validation))
    return evaluate(truth=y_validation, predictions=model.predict(x_validation),
                    class_order=config.class_order, metadata=metadata)


def prepare_splits(*, config: TrainingConfig, train: Split, validation: Split):
    """Validate Train and Validation before a model is created or fitted."""
    if not isinstance(config, TrainingConfig):
        raise ValueError("config must be a TrainingConfig")
    x_train, y_train = validate_split(train, config.feature_names, config.class_order)
    x_validation, y_validation = validate_split(
        validation, config.feature_names, config.class_order
    )
    train_labels = set(y_train)
    missing_train = [label for label in config.class_order if label not in train_labels]
    if missing_train:
        raise ValueError(f"Train is missing configured classes: {missing_train}")
    validation_labels = set(y_validation)
    metadata = {
        "data_source": "synthetic",
        "split": "validation",
        "seed": config.seed,
        "feature_names": list(config.feature_names),
        "n_features": len(config.feature_names),
        "n_classes": len(config.class_order),
        "train_rows": len(x_train),
        "validation_rows": len(x_validation),
        "validation_missing_classes": [
            label for label in config.class_order if label not in validation_labels
        ],
    }
    return x_train, y_train, x_validation, y_validation, metadata
