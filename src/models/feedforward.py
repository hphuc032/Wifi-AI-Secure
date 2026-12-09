"""CPU FeedForward adapter for ordered synthetic numeric matrices."""
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass
from math import isfinite

import torch
from sklearn.exceptions import NotFittedError
from sklearn.metrics import f1_score
from torch import nn

from src.training.validation import Split, names, numeric_row, require_sequence, validate_split


@dataclass(frozen=True)
class FeedForwardConfig:
    hidden_layers: tuple[int, ...] = (32, 16)
    dropout: float = 0.1
    batch_norm: bool = True
    learning_rate: float = 0.01
    epochs: int = 40
    patience: int = 6
    batch_size: int = 16
    class_weight: str | None = None
    threads: int = 1

    def __post_init__(self):
        if (not isinstance(self.hidden_layers, tuple) or not 1 <= len(self.hidden_layers) <= 4
                or any(type(width) is not int or not 1 <= width <= 256
                       for width in self.hidden_layers)):
            raise ValueError("hidden_layers must contain one to four widths in [1, 256]")
        for field, low, high in (("epochs", 1, 200), ("patience", 1, 100),
                                 ("batch_size", 2, 256), ("threads", 1, 4)):
            value = getattr(self, field)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"invalid {field}")
        if type(self.batch_norm) is not bool:
            raise ValueError("batch_norm must be boolean")
        if type(self.dropout) not in (int, float) or not 0 <= self.dropout < 1:
            raise ValueError("dropout must be in [0, 1)")
        if type(self.learning_rate) not in (int, float) or not 0 < self.learning_rate <= 1:
            raise ValueError("learning_rate must be in (0, 1]")
        if self.class_weight not in (None, "balanced"):
            raise ValueError("class_weight must be balanced or None")

    def to_metadata(self):
        return asdict(self) | {"hidden_layers": list(self.hidden_layers)}


@contextmanager
def cpu_threads(count):
    """Use a temporary global intra-op budget for sequential prototype runs."""
    previous = torch.get_num_threads()
    if previous != count:
        torch.set_num_threads(count)
    try:
        yield
    finally:
        if previous != count:
            torch.set_num_threads(previous)


def _tensor(rows):
    try:
        result = torch.tensor(rows, dtype=torch.float32, device="cpu")
    except (OverflowError, RuntimeError) as exc:
        raise ValueError("features cannot be represented as float32") from exc
    if not torch.isfinite(result).all():
        raise ValueError("features must be finite in float32")
    return result


class FeedForward:
    def __init__(self, feature_names, class_order, config=None):
        self.feature_names = names(feature_names, "feature_names")
        self.class_order = names(class_order, "class_order")
        if len(self.class_order) < 2:
            raise ValueError("classification requires at least two classes")
        self.config = FeedForwardConfig() if config is None else config
        if not isinstance(self.config, FeedForwardConfig):
            raise ValueError("config must be a FeedForwardConfig")
        self._model = None
        self._provenance = None
        self.training_summary = None

    def evaluation_provenance(self):
        if self._provenance is None:
            raise NotFittedError("fit FeedForward before evaluation")
        return deepcopy(self._provenance)

    def _network(self):
        layers = []
        width = len(self.feature_names)
        for next_width in self.config.hidden_layers:
            layers.append(nn.Linear(width, next_width, device="cpu", dtype=torch.float32))
            if self.config.batch_norm:
                layers.append(nn.BatchNorm1d(next_width, device="cpu", dtype=torch.float32))
            layers.extend((nn.ReLU(), nn.Dropout(self.config.dropout)))
            width = next_width
        layers.append(nn.Linear(width, len(self.class_order), device="cpu", dtype=torch.float32))
        return nn.Sequential(*layers)

    @staticmethod
    def _validation_metrics(model, features, labels):
        model.eval()
        with torch.inference_mode():
            logits = model(features)
            loss = nn.functional.cross_entropy(logits, labels).item()
            macro_f1 = f1_score(
                labels.tolist(), logits.softmax(dim=1).argmax(dim=1).tolist(),
                labels=list(range(logits.shape[1])), average="macro", zero_division=0,
            )
            return float(macro_f1), loss

    def fit(self, train: Split, validation: Split, *, seed: int):
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("invalid seed")
        train_rows, train_labels = validate_split(train, self.feature_names, self.class_order)
        valid_rows, valid_labels = validate_split(validation, self.feature_names, self.class_order)
        counts = Counter(train_labels)
        if set(counts) != set(self.class_order):
            raise ValueError("Train must cover every canonical class")
        mapping = {label: i for i, label in enumerate(self.class_order)}
        x_train, x_valid = _tensor(train_rows), _tensor(valid_rows)
        y_train, y_valid = (
            torch.tensor([mapping[label] for label in labels], dtype=torch.long, device="cpu")
            for labels in (train_labels, valid_labels)
        )
        weights = None
        if self.config.class_weight == "balanced":
            weights = torch.tensor(
                [len(train_labels) / (len(mapping) * counts[label]) for label in self.class_order],
                dtype=torch.float32, device="cpu",
            )
        criterion = nn.CrossEntropyLoss(weight=weights)
        with cpu_threads(self.config.threads), torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(seed)
            generator = torch.Generator(device="cpu").manual_seed(seed)
            model = self._network()
            optimizer = torch.optim.Adam(model.parameters(), lr=self.config.learning_rate)
            best_f1, best_loss, best_epoch, checkpoint = -1.0, float("inf"), 0, None
            loss_history, f1_history = [], []
            for epoch in range(1, self.config.epochs + 1):
                model.train()
                order = torch.randperm(len(x_train), generator=generator, device="cpu")
                batches = list(order.split(self.config.batch_size))
                # Keep every sample and avoid a singleton BatchNorm training batch.
                if self.config.batch_norm and len(batches) > 1 and len(batches[-1]) == 1:
                    tail = batches.pop()
                    batches[-1] = torch.cat((batches[-1], tail))
                for indices in batches:
                    optimizer.zero_grad()
                    loss = criterion(model(x_train[indices]), y_train[indices])
                    if not torch.isfinite(loss):
                        raise ValueError("nonfinite training loss")
                    loss.backward()
                    optimizer.step()
                macro_f1, loss = self._validation_metrics(model, x_valid, y_valid)
                if not isfinite(loss):
                    raise ValueError("nonfinite validation loss")
                loss_history.append(loss)
                f1_history.append(macro_f1)
                if (macro_f1, -loss) > (best_f1, -best_loss):
                    best_f1, best_loss, best_epoch = macro_f1, loss, epoch
                    checkpoint = {name: tensor.detach().clone() for name, tensor in model.state_dict().items()}
                if epoch - best_epoch >= self.config.patience:
                    break
            model.load_state_dict(checkpoint)
            model.eval()
        self._model = model
        self._provenance = {
            "model_name": "feedforward", "seed": seed, "config": self.config.to_metadata(),
            "feature_names": list(self.feature_names), "class_order": list(self.class_order),
            "label_mapping": mapping,
        }
        self.training_summary = {
            "best_epoch": best_epoch, "epochs_run": len(loss_history),
            "checkpoint_policy": "macro_f1_then_loss_then_earliest_epoch",
            "min_delta": 0.0,
            "validation_loss": loss_history, "best_validation_loss": best_loss,
            "validation_macro_f1": f1_history, "best_validation_macro_f1": best_f1,
            "early_stopped": len(loss_history) < self.config.epochs,
            "class_weights": None if weights is None else weights.tolist(),
        }

    def _inference_input(self, features):
        if self._model is None:
            raise NotFittedError("fit FeedForward before prediction")
        rows = require_sequence(features, "features")
        if not rows:
            raise ValueError("features must not be empty")
        return _tensor(tuple(numeric_row(row, len(self.feature_names), f"features[{i}]")
                             for i, row in enumerate(rows)))

    def _infer(self, features, *, probabilities=False):
        x = self._inference_input(features)
        self._model.eval()
        with cpu_threads(self.config.threads), torch.inference_mode():
            logits = self._model(x)
            if not torch.isfinite(logits).all():
                raise ValueError("model returned nonfinite logits")
            return logits.softmax(dim=1) if probabilities else logits

    def predict_logits(self, features):
        return self._infer(features)

    def predict_proba(self, features):
        return tuple(tuple(row) for row in self._infer(features, probabilities=True).tolist())

    def predict(self, features):
        return tuple(self.class_order[row.index(max(row))] for row in self.predict_proba(features))
