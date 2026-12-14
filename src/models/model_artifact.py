"""Load experimental replay models from independently approved deployment artifacts."""
from dataclasses import dataclass, fields
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re

from src.models.random_forest import RandomForest
from src.models.verified_replay_bundle import (
    BundleVerificationError, ReplayModel, VerifiedBundleIdentity, VerifiedReplayBundle,
    loaded_model_sha256,
)
from src.models.xgboost_classifier import XGBoost, XGBoostConfig
from src.training.validation import names

_MAGIC = b"wifi-ai-model-v1\n"
_MAX_ARTIFACT_BYTES = 128 * 1024 * 1024
_FAMILIES = ("random_forest", "xgboost", "feedforward")
# Startup config only. Requests and manifests cannot opt into a wider profile.
_PROFILE = os.environ.get("WIFI_AI_RUNTIME_PROFILE", "xgboost")


def _check_disk_family(family: str) -> None:
    if family == "random_forest":
        raise BundleVerificationError("RandomForest disk loading blocked")
    if _PROFILE not in ("xgboost", "full-regression"):
        raise BundleVerificationError("unknown AI runtime profile")
    if family != "xgboost" and not (_PROFILE == "full-regression" and family == "feedforward"):
        raise BundleVerificationError("unsupported disk family for XGBoost runtime")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise BundleVerificationError("duplicate JSON key")
    return result


def _reject_constant(value: str) -> None:
    raise BundleVerificationError(f"invalid JSON numeric constant: {value}")


def _read_json(content: bytes) -> object:
    return json.loads(content, object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def _check_digest(value: object) -> None:
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise BundleVerificationError("expected a lowercase SHA-256")


@dataclass(frozen=True, slots=True)
class TrustedModelManifest:
    """Deployment configuration. Its source must be controlled by the server operator."""

    model_family: str
    artifact_file: str
    artifact_file_sha256: str
    identity: VerifiedBundleIdentity
    feature_order: tuple[str, ...]
    feature_dtype: str
    class_order: tuple[str, ...]
    training_source: str
    training_evidence: None

    @classmethod
    def read(cls, path: str | Path) -> "TrustedModelManifest":
        """Parse a local deployment JSON file with strict fields and no inferred digests."""
        values = _read_json(Path(path).read_bytes())
        identity_keys = {field.name for field in fields(VerifiedBundleIdentity)}
        own_keys = {field.name for field in fields(cls)} - {"identity"}
        if type(values) is not dict or values.keys() != identity_keys | own_keys:
            raise BundleVerificationError("invalid deployment manifest fields")
        identity = VerifiedBundleIdentity(**{key: values[key] for key in identity_keys})
        for key in identity_keys - {"preprocessing_format_version"}:
            if type(values[key]) is not str or not values[key].strip():
                raise BundleVerificationError(f"invalid manifest {key}")
        for key in ("artifact_file_sha256", "model_artifact_sha256", "feature_mapping_sha256",
                    "preprocessing_state_sha256"):
            _check_digest(values[key])
        filename = values["artifact_file"]
        if type(filename) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", filename):
            raise BundleVerificationError("artifact_file must be a deployment filename")
        family = values["model_family"]
        if (type(family) is not str or family not in _FAMILIES or identity.model_name != family
                or values["feature_dtype"] != "float64" or values["training_source"] != "synthetic"
                or values["training_evidence"] is not None or identity.fit_scope != "EXPERIMENTAL"
                or identity.execution_mode != "EXPERIMENTAL"
                or identity.feature_mapping_version != "1.0" or identity.feature_schema_version != "1.0"
                or type(identity.preprocessing_format_version) is not int
                or identity.preprocessing_format_version != 2 or identity.preprocessing_version != "2"):
            raise BundleVerificationError("unsupported experimental deployment manifest")
        if type(values["feature_order"]) is not list or type(values["class_order"]) is not list:
            raise BundleVerificationError("manifest orders must be JSON arrays")
        return cls(family, filename, values["artifact_file_sha256"], identity,
                   names(values["feature_order"], "feature_order"), values["feature_dtype"],
                   names(values["class_order"], "class_order"), values["training_source"], None)


def save_model_artifact(path: str | Path, model: ReplayModel) -> str:
    """Export a fitted adapter into a new file and return exact-byte SHA-256."""
    provenance = model.evaluation_provenance()
    family = provenance["model_name"]
    loaded_model_sha256(model)  # Reject unfitted and unsupported adapters.
    if type(model) is RandomForest:
        import skops.io

        payload = skops.io.dumps(model._model)
    elif type(model) is XGBoost:
        payload = bytes(model._model.get_booster().save_raw(raw_format="ubj"))
    else:
        import torch

        stream = BytesIO()
        torch.save(model._model.state_dict(), stream)
        payload = stream.getvalue()
    header = json.dumps(
        {"family": family, "provenance": provenance}, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")
    content = _MAGIC + header + b"\n" + payload
    if len(content) > _MAX_ARTIFACT_BYTES:
        raise BundleVerificationError("model artifact exceeds size limit")
    with Path(path).open("xb") as stream:
        stream.write(content)
    return sha256(content).hexdigest()


def _decode_model(content: bytes, manifest: TrustedModelManifest) -> ReplayModel:
    _check_disk_family(manifest.model_family)
    if not content.startswith(_MAGIC):
        raise BundleVerificationError("invalid artifact format")
    header, separator, payload = content[len(_MAGIC):].partition(b"\n")
    if not separator or not payload:
        raise BundleVerificationError("incomplete artifact")
    metadata = _read_json(header)
    if (type(metadata) is not dict or metadata.keys() != {"family", "provenance"}
            or metadata["family"] != manifest.model_family or type(metadata["provenance"]) is not dict):
        raise BundleVerificationError("artifact model family mismatch")
    provenance = metadata["provenance"]
    if (provenance.get("feature_names") != list(manifest.feature_order)
            or provenance.get("class_order") != list(manifest.class_order)
            or provenance.get("model_name") != manifest.identity.model_name):
        raise BundleVerificationError("artifact model provenance or order mismatch")
    seed = provenance.get("seed")
    if type(seed) is not int or not 0 <= seed < 2**32 or type(provenance.get("config")) is not dict:
        raise BundleVerificationError("invalid fitted provenance")
    config = dict(provenance["config"])
    if manifest.model_family == "feedforward":
        from src.models.feedforward import FeedForward, FeedForwardConfig

        config["hidden_layers"] = tuple(config["hidden_layers"])
        model = FeedForward(manifest.feature_order, manifest.class_order, FeedForwardConfig(**config))
    else:
        model = XGBoost(manifest.feature_order, manifest.class_order, XGBoostConfig(**config))
    if type(model) is XGBoost:
        from xgboost import XGBClassifier

        # Native loader also accepts legacy formats. Only accept the pinned v1 UBJ writer.
        if not payload.startswith(b"{L" + (7).to_bytes(8, "big") + b"learner{"):
            raise BundleVerificationError("expected XGBoost UBJ payload")
        backend = XGBClassifier(**config, random_state=seed, device="cpu")
        backend.load_model(bytearray(payload))
        runtime = json.loads(backend.get_booster().save_config())["learner"]["generic_param"]
        if (backend.n_features_in_ != len(manifest.feature_order)
                or runtime["device"] != "cpu"
                or tuple(backend.classes_) != tuple(range(len(manifest.class_order)))):
            raise BundleVerificationError("invalid fitted XGBoost backend")
        model._model = backend
        model.fitted_seed = seed
    else:
        import torch

        with torch.random.fork_rng(devices=[]):
            backend = model._network()
        tensors = torch.load(BytesIO(payload), map_location="cpu", weights_only=True)
        expected = backend.state_dict()
        if (not isinstance(tensors, dict) or tensors.keys() != expected.keys()
                or any(type(tensor) is not torch.Tensor or tensor.shape != expected[key].shape
                       or tensor.dtype != expected[key].dtype or not torch.isfinite(tensor).all()
                       for key, tensor in tensors.items())):
            raise BundleVerificationError("invalid FeedForward state tensors")
        backend.load_state_dict(tensors, strict=True)
        model._model = backend.eval()
        model._provenance = provenance
    if model.evaluation_provenance() != provenance:
        raise BundleVerificationError("invalid restored model provenance")
    return model


def load_verified_replay_bundle(
    artifact_path: str | Path, *, manifest_path: str | Path,
    mapping_path: str | Path, state_path: str | Path,
) -> VerifiedReplayBundle:
    """Build one verified runtime at startup from server-side deployment paths."""
    manifest = TrustedModelManifest.read(manifest_path)
    _check_disk_family(manifest.model_family)
    path = Path(artifact_path)
    if path.name != manifest.artifact_file:
        raise BundleVerificationError("artifact filename differs from trusted manifest")
    with path.open("rb") as stream:
        content = stream.read(_MAX_ARTIFACT_BYTES + 1)
    if len(content) > _MAX_ARTIFACT_BYTES or sha256(content).hexdigest() != manifest.artifact_file_sha256:
        raise BundleVerificationError("artifact file checksum mismatch")
    try:
        model = _decode_model(content, manifest)
        if loaded_model_sha256(model) != manifest.identity.model_artifact_sha256:
            raise BundleVerificationError("loaded model fingerprint mismatch")
    except BundleVerificationError:
        raise
    except Exception as exc:
        raise BundleVerificationError("invalid model artifact or fitted state") from exc
    return VerifiedReplayBundle.load(
        mapping_path, state_path, model=model, expected=manifest.identity,
        model_training_source=manifest.training_source,
    )
