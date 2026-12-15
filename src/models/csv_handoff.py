"""M2 CPU UBJ handoff. Separate from the legacy APP manifest and startup."""
import numpy as np
from xgboost import XGBClassifier

from src.models.verified_replay_bundle import loaded_model_sha256
from src.models.xgboost_classifier import XGBoost, XGBoostConfig
from src.training.csv_adapter import BINARY, check
from src.training import conditional_xgb as gate


def prepare(api, raw, state, pin, *, ablate=False):
    from src.data.awid3_csv_derived.transform import transform

    check(api.sha(state) == pin, "state pin")
    frozen = api.decode(state)
    if frozen["source"] == gate.SOURCE:
        from src.data.awid3_csv_derived.conditional import transform_frozen
        prepared, meta = transform_frozen(raw, api.ORDER, state, pin)
    else:
        prepared, meta = transform(raw, names=api.ORDER, state_bytes=state, expected_sha256=pin)
    names = api.SPECIFICATION["prepared"]
    check(meta["feature_order_sha256"] == api.digest(names) and
          meta["schema"] == api.digest(api.SPECIFICATION), "projection identity")
    if ablate:
        keep = [i for i, name in enumerate(names) if not name.startswith("fc_pair_")]
        prepared = np.ascontiguousarray(prepared[:, keep])
        names = [names[i] for i in keep]
        check(names == [n for n in api.ORDER if n not in ("wlan.fc.type", "wlan.fc.subtype")],
              "ablation mapping")
    return prepared, tuple(names)


def export(api, folder, model, state, context, raw, prepared):
    """Freeze the evaluated instance and independent pre-serialization oracle."""
    scores = model.predict_proba(prepared.tolist())
    reference = dict(raw=raw.tolist(), prepared=prepared.tolist(), probabilities=scores,
                     predictions=model.predict(prepared.tolist()))
    files = {"model.ubj": bytes(model._model.get_booster().save_raw(raw_format="ubj")),
             "state.json": state, "reference.json": api.canonical(reference)}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    manifest = dict(version="m2-xgb/v1", execution_mode="EXPERIMENTAL", source=context.get("source", "SYNTHETIC"),
                    model_name="xgboost", model_version="m2-v1", context=context,
                    raw_order=api.ORDER, feature_order=model.feature_names, feature_dtype="<f8",
                    class_order=model.class_order, mapping=api.PINS,
                    model_artifact_sha256=loaded_model_sha256(model),
                    artifact_file_sha256=api.sha(files["model.ubj"]),
                    files={key: api.sha(data) for key, data in files.items()})
    (folder / "manifest.json").write_bytes(api.canonical(manifest))
    return api.digest(manifest)


def verify_package(api, folder, trusted_sha):
    """Verify bytes before load, then replay both input modes without fitting."""
    def read(name, pin):
        path = folder / name
        check(not path.is_symlink() and path.stat().st_size <= 64 << 20, "artifact limits")
        data = path.read_bytes()
        check(api.sha(data) == pin, "artifact digest")
        return data

    m = api.decode(read("manifest.json", trusted_sha))
    c = m["context"]
    real = m["source"] == gate.SOURCE
    if real:
        from src.data.awid3_csv_derived.temporal import PIN
        check(gate.reviewed(c["approval_sha256"]) and c["sequence_sha256"] == PIN
              and c["capture_independent"] is False and c["evaluation"] == "EXPLORATORY",
              "untrusted real provenance")
    order = BINARY if c["task"] == "binary" else api.CLASSES
    check(m["version"] == "m2-xgb/v1" and m["execution_mode"] == "EXPERIMENTAL"
          and m["source"] == c.get("source", "SYNTHETIC") and m["source"] in ("SYNTHETIC", gate.SOURCE) and m["model_name"] == "xgboost"
          and m["model_version"] == "m2-v1" and m["mapping"] == api.PINS
          and m["feature_dtype"] == "<f8" and m["raw_order"] == list(api.ORDER)
          and m["feature_order"] == api.SPECIFICATION["prepared"]
          and m["class_order"] == list(order) and c["task"] in ("binary", "multiclass")
          and not c["ablate"] and c["family"] == "xgb", "manifest scope or order")
    payload, state, reference = [read(k, m["files"][k]) for k in
                                 ("model.ubj", "state.json", "reference.json")]
    check(api.sha(payload) == m["artifact_file_sha256"]
          and payload.startswith(b"{L" + (7).to_bytes(8, "big") + b"learner{"), "UBJ identity")
    s = api.decode(state)
    check(s["release_id"] == c["dataset"] and s["split_digest"] == c["split"]
          and s["source"] == m["source"] and s["code_sha"] == (c["state_code_sha"] if real else c["code_sha"]) and s["seed"] == c["seed"]
          and s["selector"] == "ALL" and s["train_sha256"] == c["train_sha256"], "state binding")
    ref = api.decode(reference)
    x, names = prepare(api, np.array(ref["raw"], dtype="<f8"), state, c["state_sha256"])
    prepared = np.array(ref["prepared"], dtype="<f8")
    check(np.array_equal(x, prepared), "Prepared mismatch")
    config = XGBoostConfig(**c["parameters"])
    model = XGBoost(names, order, config)
    backend = XGBClassifier(**c["parameters"], random_state=c["seed"], device="cpu")
    backend.load_model(bytearray(payload))
    check(backend.n_features_in_ == len(names) and tuple(backend.classes_) == tuple(range(len(order))),
          "backend schema")
    model._model, model.fitted_seed = backend, c["seed"]
    check(loaded_model_sha256(model) == m["model_artifact_sha256"], "runtime fingerprint")
    delta = 0.0
    for features in (x, prepared):
        rows = features.tolist()
        scores = np.array([row for start in range(0, len(rows), 256)
                           for row in model.predict_proba(rows[start:start + 256])])
        expected = np.asarray(ref["probabilities"])
        check(scores.shape == expected.shape and np.allclose(scores, expected, rtol=0, atol=1e-7)
              and list(model.predict(rows)) == ref["predictions"], "oracle mismatch")
        delta = max(delta, float(np.abs(scores - expected).max()))
    return delta
