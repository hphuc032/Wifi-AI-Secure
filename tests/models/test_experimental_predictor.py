"""Integration tests against the DATA and APP code in a combined checkout."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from dataclasses import asdict, replace
from importlib.util import find_spec
from io import BytesIO
import json
from pathlib import Path
from pickle import dumps
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch

import numpy as np

from src.models.experimental_predictor import ExperimentalPredictor
from src.models.feature_fusion_input import FEATURE_NAMES, read_normalized_mapping
from src.models.feedforward import FeedForward, FeedForwardConfig
from src.models.random_forest import RandomForest
from src.models.xgboost_classifier import XGBoost
from src.models.verified_replay_bundle import (
    BundleVerificationError, VerifiedBundleIdentity, VerifiedReplayBundle, loaded_model_sha256,
)
from src.training.validation import Split


ARTIFACTS = Path(__file__).resolve().parents[2] / "data/processed/awid3_feature_fusion"
MAPPING = "eb5f6d9095ab56f5c6a8308bd27c42b60727ad2e028238b2a63814ee0459ad6c"
STATE = "18301043631bbb027efeec0283a73233a021a1e3246c456f9b1064a26cc80516"


@unittest.skipUnless((ARTIFACTS / "feature_mapping.json").is_file() and find_spec("src.api"),
                     "requires the combined DATA–AI–APP snapshot")
class ExperimentalIntegrationTests(unittest.TestCase):
    def test_official_artifacts_models_and_app(self):
        from fastapi.testclient import TestClient

        from src.alerts.rules import AlertPolicy
        from src.api.data_predictor_bridge import DataPredictorBridge
        from src.api.inference import ExperimentalInference
        from src.api.main import create_app
        from src.api.predictor_integration import PredictorAdapter, PredictorMetadata
        from src.data.feature_mapping import FeatureMapping
        from src.data.preprocessing import DataPreprocessor

        mapping_path = ARTIFACTS / "feature_mapping.json"
        state_path = ARTIFACTS / "preprocessing_state.experimental.json"
        with self.assertRaisesRegex(ValueError, "mapping fields"):
            read_normalized_mapping(mapping_path)
        with self.assertRaisesRegex(ValueError, "checksum"):
            ExperimentalPredictor.load(
                mapping_path, state_path, mapping_digest=MAPPING, state_digest="0" * 64,
                model=None, model_name="fixture", model_version="1", model_training_source="synthetic",
            )
        mapping = FeatureMapping.load(mapping_path)
        processor = DataPreprocessor.load(state_path, expected_schema=mapping.to_schema())
        columns = tuple(processor.to_dict()["feature_names"])
        labels = tuple(mapping.class_names[str(i)] for i in range(14))
        model_order = labels[::-1]
        raw = np.random.default_rng(42).uniform(0.1, 0.8, (42, 16))
        transformed = processor.transform(raw, feature_names=FEATURE_NAMES)
        rows = tuple(map(tuple, transformed.matrix))
        train = Split(rows[:28], labels * 2, columns)
        valid = Split(rows[28:], labels, columns)
        probe = raw[:3].copy()
        probe[0, 0] = np.nan
        prepared = processor.transform(probe, feature_names=FEATURE_NAMES)
        for model in (RandomForest(columns, model_order), XGBoost(columns, model_order),
                      FeedForward(columns, model_order, FeedForwardConfig(epochs=2))):
            with self.subTest(model=type(model).__name__):
                if isinstance(model, FeedForward):
                    model.fit(train, valid, seed=42)
                else:
                    model.fit(train.features, train.labels, seed=42)
                load_kwargs = dict(mapping_digest=MAPPING, state_digest=STATE, model=model,
                                   model_name=model.evaluation_provenance()["model_name"],
                                   model_version="synthetic-experimental-v1",
                                   model_training_source="synthetic")
                for changes in ({"model_training_source": None}, {"model_name": "wrong"}):
                    with self.assertRaises(ValueError):
                        ExperimentalPredictor.load(mapping_path, state_path, **(load_kwargs | changes))
                predictor = ExperimentalPredictor.load(mapping_path, state_path, **load_kwargs)
                for code, label in enumerate(labels):
                    original, canonical = predictor.decode_data_code(code)
                    self.assertEqual((original, canonical), (str(code), label))
                    self.assertEqual(predictor.encode_label(label), code)
                self.assertEqual(predictor.decode_data_code(predictor.normal_code)[1], "Normal")
                with self.assertRaises(ValueError):
                    predictor.decode_data_code(14)
                with self.assertRaises(ValueError):
                    predictor.encode_label("unknown")
                fitted = predictor._processor
                before = fitted.to_dict()
                self.assertEqual(predictor.provenance(inference_input_source="synthetic")
                                 ["preprocessing_fit_scope"], "EXPERIMENTAL")
                with (patch.object(fitted, "fit", side_effect=AssertionError("refit")),
                      patch.object(fitted, "fit_transform", create=True,
                                   side_effect=AssertionError("fit_transform")),
                      patch.object(fitted, "transform", wraps=fitted.transform) as transform,
                      patch.object(model, "predict", wraps=model.predict) as predict):
                    records = predictor.predict_raw(probe, feature_names=FEATURE_NAMES)
                    transform.assert_called_once()
                    predict.assert_called_once_with(tuple(map(tuple, prepared.matrix)))
                    self.assertEqual(records, predictor.predict_transformed(prepared))
                    self.assertEqual(transform.call_count, 1)
                    for invalid, names in (
                        (probe, FEATURE_NAMES[::-1]), (probe, FEATURE_NAMES[:-1]),
                        (probe, FEATURE_NAMES + ("axis_16",)),
                        (probe, FEATURE_NAMES[:-1] + (FEATURE_NAMES[0],)),
                        (probe.astype("float32"), FEATURE_NAMES), (probe[:, :-1], FEATURE_NAMES),
                        (np.full((1, 16), np.inf), FEATURE_NAMES),
                    ):
                        with self.assertRaises(ValueError):
                            predictor.predict_raw(invalid, feature_names=names)
                    self.assertEqual(predict.call_count, 2)
                    self.assertEqual(predictor.predict_raw(np.empty((0, 16)),
                                                          feature_names=FEATURE_NAMES), [])
                    self.assertEqual(len(predictor.predict_raw(probe[:1],
                                                              feature_names=FEATURE_NAMES)), 1)
                self.assertEqual(fitted.to_dict(), before)
                bad_provenance = model.evaluation_provenance() | {"seed": -1}
                with patch.object(model, "evaluation_provenance", return_value=bad_provenance):
                    with self.assertRaisesRegex(ValueError, "changed"):
                        predictor.predict_transformed(prepared)
                with patch.object(model, "predict", return_value=("unknown",) * len(probe)):
                    with self.assertRaisesRegex(ValueError, "model output"):
                        predictor.predict_transformed(prepared)
                scores = model.predict_proba(tuple(map(tuple, prepared.matrix)))
                self.assertEqual(len(records), len(probe))
                self.assertEqual([record["predicted_label"] for record in records],
                                 [model_order[row.index(max(row))] for row in scores])
                metadata = PredictorMetadata.model_validate(predictor.metadata)
                batch = DataPredictorBridge(mapping_path, expected=metadata, mode="technical").prepare(prepared)
                validated = PredictorAdapter(predictor, expected=metadata).predict(batch)
                self.assertEqual([record.model_dump(exclude_none=True) for record in validated], records)
                self.check_batch_parity(predictor, model, fitted, mapping_path, metadata)
                policy = AlertPolicy(model_name=metadata.model_name, model_version=metadata.model_version,
                                     known_labels=labels, confidence_calibrated=False, label_rules=(),
                                     anomaly_rule=None)
                with TemporaryDirectory() as folder:
                    token = "fixture_" * 5
                    app = create_app(Path(folder) / "events.sqlite3",
                                     experimental_inference=ExperimentalInference(
                                         predictor, expected=metadata, policy=policy),
                                     experimental_inference_token=token)
                    with TestClient(app) as client:
                        response = client.post("/experimental/inference",
                            headers={"Authorization": f"Bearer {token}"}, json={
                                "source": "synthetic", "schema_version": batch.schema_version,
                                "preprocessing_version": batch.preprocessing_version,
                                "feature_names": batch.feature_names, "rows": batch.rows,
                            })
                        self.assertEqual(response.status_code, 201, response.text)
                        events = response.json()
                        self.assertEqual([event["predicted_label"] for event in events],
                                         [record["predicted_label"] for record in records])
                        self.assertTrue(all(event["confidence"] is None and not event["alert"]
                                            for event in events))
                        self.assertEqual({e["event_id"]: e for e in events},
                                         {e["event_id"]: e for e in client.get("/events").json()})
                self.check_verified_bundle(mapping_path, state_path, model, metadata, batch, records)

    def check_batch_parity(self, predictor, model, processor, mapping_path, metadata):
        from src.api.data_predictor_bridge import DataPredictorBridge
        from src.api.predictor_integration import PredictorAdapter

        schema = tuple((name, "float") for name in FEATURE_NAMES)
        adapter = PredictorAdapter(predictor, expected=metadata)
        bridge = DataPredictorBridge(mapping_path, expected=metadata, mode="technical")
        fixture = np.random.default_rng(81).uniform(0.1, 0.8, (1024, 16))
        fitted = processor.to_dict()
        # Compare in-memory state only. There is no deserialization.
        before = dumps(model._model) if not isinstance(model, FeedForward) else {
            key: value.detach().clone() for key, value in model._model.state_dict().items()
        }
        for size in (0, 1, 16, 255, 256, 257, 1024):
            with self.subTest(batch_size=size):
                raw = fixture[:size]
                if size and find_spec("src.app.csv_replay"):
                    from src.app.csv_replay import iter_validated_csv_batches

                    lines = [",".join(FEATURE_NAMES), *(",".join(map(repr, row))
                             for row in raw.tolist())]
                    stream = BytesIO(("\n".join(lines) + "\n").encode())
                    chunks = list(iter_validated_csv_batches(stream, schema))
                    self.assertEqual(tuple(row for chunk in chunks for row in chunk),
                                     tuple(map(tuple, raw.tolist())))
                else:
                    chunks = [raw[i:i + 256] for i in range(0, size, 256)]
                with (patch.object(processor, "fit", side_effect=AssertionError("refit")),
                      patch.object(processor, "fit_transform", create=True,
                                   side_effect=AssertionError("fit_transform")),
                      patch.object(processor, "transform", wraps=processor.transform) as transform):
                    full = predictor.predict_raw(raw, feature_names=FEATURE_NAMES)
                    transform.assert_called_once()
                    prepared = processor.transform(raw, feature_names=FEATURE_NAMES)
                    transform.reset_mock()
                    direct = [event.model_dump(exclude_none=True)
                              for event in adapter.predict(bridge.prepare(prepared))]
                    transform.assert_not_called()
                    chunked = [record for chunk in chunks for record in predictor.predict_raw(
                        np.array(chunk, dtype=np.float64), feature_names=FEATURE_NAMES)]
                    self.assertEqual(transform.call_count, len(chunks))
                self.assertEqual(len(full), size)
                self.assertEqual(full, direct)
                self.assertEqual(full, chunked)
        self.assertEqual(processor.to_dict(), fitted)
        if isinstance(model, FeedForward):
            for key, tensor in model._model.state_dict().items():
                self.assertTrue(tensor.equal(before[key]))
        else:
            self.assertEqual(dumps(model._model), before)

    def check_verified_bundle(self, mapping_path, state_path, model, metadata, batch, records):
        from src.api.predictor_integration import PredictorAdapter

        expected = VerifiedBundleIdentity(
            metadata.model_name, metadata.model_version, loaded_model_sha256(model),
            "1.0", MAPPING, 2, metadata.preprocessing_version, STATE,
            "EXPERIMENTAL", metadata.feature_schema_version,
        )
        with TemporaryDirectory() as folder:
            mapping = Path(folder) / "mapping.json"
            state = Path(folder) / "state.json"
            mapping.write_bytes(mapping_path.read_bytes())
            state.write_bytes(state_path.read_bytes())

            def load(identity):
                return VerifiedReplayBundle.load(mapping, state, model=model, expected=identity,
                                                 model_training_source="synthetic")

            bundle = load(expected)
            persist = Mock()

            def run_batch(runtime, pinned):
                with runtime.verified_batch(pinned):
                    predicted = PredictorAdapter(runtime, expected=metadata).predict(batch)
                persist(predicted)

            run_batch(bundle, expected)
            self.assertEqual([r.model_dump(exclude_none=True) for r in persist.call_args.args[0]], records)
            self.assertEqual(bundle.verify(expected), expected)
            self.assertEqual(bundle.verify_identity(expected), bundle.identity)
            self.assertEqual(VerifiedBundleIdentity(**json.loads(json.dumps(asdict(bundle.identity)))),
                             expected)
            self.assertNotIn("execution_mode", bundle.identity.app_provenance())
            self.assertEqual(bundle.metadata, load(expected).metadata)
            self.assertEqual(json.loads(json.dumps(bundle.mapping_metadata))["mapping_version"], "1.0")
            state_metadata = bundle.preprocessing_metadata
            self.assertEqual(json.loads(json.dumps(state_metadata))["fit_metadata"]["fit_scope"],
                             "EXPERIMENTAL")
            bundle.mapping_metadata["features"][0]["canonical_name"] = "changed"
            bundle.preprocessing_metadata["fit_metadata"]["fit_scope"] = "changed"
            self.assertEqual(bundle.mapping_metadata["features"][0]["canonical_name"], FEATURE_NAMES[0])
            self.assertEqual(bundle.preprocessing_metadata, state_metadata)
            with self.assertRaisesRegex(BundleVerificationError, "reinitialized"):
                bundle.__init__(mapping, state, model=model, expected=expected,
                                model_training_source="synthetic")

            self.check_public_bundle_api(bundle)
            persist.assert_called_once()
            for path in (mapping, state):
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                with patch.object(bundle._predictor, "predict", wraps=bundle._predictor.predict) as predict:
                    with self.assertRaisesRegex(ValueError, "checksum"):
                        run_batch(bundle, expected)
                    predict.assert_not_called()
                path.write_bytes(original)
            with patch.object(bundle._predictor._processor, "to_dict", return_value={}):
                with self.assertRaisesRegex(BundleVerificationError, "preprocessing"):
                    run_batch(bundle, expected)
            original = mapping.read_bytes()
            try:
                with self.assertRaisesRegex(BundleVerificationError, "checksum"):
                    with bundle.verified_batch(expected):
                        PredictorAdapter(bundle, expected=metadata).predict(batch)
                        mapping.write_bytes(original + b" ")
            finally:
                mapping.write_bytes(original)
            persist.assert_called_once()
            with self.assertRaisesRegex(ValueError, "model provenance"):
                load(replace(expected, model_name="different-model"))
            with self.assertRaisesRegex(BundleVerificationError, "bundle metadata"):
                load(replace(expected, preprocessing_version="wrong-version"))

            self.change_model(model)
            changed_digest = loaded_model_sha256(model)
            self.assertNotEqual(changed_digest, expected.model_artifact_sha256)
            with self.assertRaisesRegex(BundleVerificationError, "artifact"):
                load(expected)
            replacement = load(replace(expected, model_artifact_sha256=changed_digest))
            self.assertEqual(replacement.metadata, bundle.metadata)
            with patch.object(replacement._predictor, "predict") as predict:
                for phase in ("batch two", "retry"):
                    with self.subTest(phase=phase), self.assertRaisesRegex(
                            BundleVerificationError, "identity mismatch"):
                        run_batch(replacement, expected)
                predict.assert_not_called()
            persist.assert_called_once()

            # The input model can change without altering the isolated runtime snapshot.
            self.assertEqual(bundle.verify_identity(expected), expected)
            run_batch(bundle, expected)
            self.assertEqual([r.model_dump(exclude_none=True) for r in persist.call_args.args[0]], records)
            self.assertEqual(persist.call_count, 2)

            # Defense in depth for unexpected drift of the actual private backend.
            self.change_model(bundle._predictor._model)
            with patch.object(bundle._predictor, "predict") as predict:
                with self.assertRaisesRegex(BundleVerificationError, "artifact"):
                    run_batch(bundle, expected)
                predict.assert_not_called()
            self.assertEqual(persist.call_count, 2)

    @staticmethod
    def change_model(model):
        if isinstance(model, RandomForest):
            model._model.estimators_[0].tree_.value.flat[0] += 1
        elif isinstance(model, XGBoost):
            booster = model._model.get_booster()
            # Use the native multiclass vector form, which survives Booster copying.
            booster.set_param({"base_score": json.dumps([0.4] * len(model.class_order))})
        else:
            next(model._model.parameters()).detach().view(-1)[0] += 1

    def check_public_bundle_api(self, bundle):
        raw = np.random.default_rng(17).uniform(0.1, 0.8, (513, 16))
        processor = bundle._predictor._processor
        with (patch.object(processor, "fit", side_effect=AssertionError("refit")),
              patch.object(processor, "fit_transform", side_effect=AssertionError("refit")),
              patch.object(processor, "transform", wraps=processor.transform) as transform):
            prepared = bundle.transform_raw(raw, feature_names=FEATURE_NAMES)
            transform.assert_called_once()
            transform.reset_mock()
            full = bundle.predict_transformed(prepared)
            transform.assert_not_called()
            with self.assertRaisesRegex(ValueError, "schema or fitted state"):
                bundle.predict_transformed(replace(prepared, metadata={}))
            with self.assertRaisesRegex(ValueError, "order"):
                bundle.transform_raw(raw, feature_names=FEATURE_NAMES[::-1])
            with self.assertRaisesRegex(ValueError, "float64"):
                bundle.transform_raw(raw.astype(np.float32), feature_names=FEATURE_NAMES)
            transform.assert_not_called()
            self.assertEqual(bundle.predict_raw(raw, feature_names=FEATURE_NAMES), full)
            transform.assert_called_once()
            transform.reset_mock()
            pieces = [
                record for start in range(0, len(raw), 256)
                for record in bundle.predict_raw(raw[start:start + 256], feature_names=FEATURE_NAMES)
            ]
            self.assertEqual(pieces, full)
            self.assertEqual(len(full), len(raw))
            self.assertEqual(transform.call_count, 3)

        if isinstance(bundle._predictor._model, RandomForest):
            entering = Event()

            def concurrent_prediction():
                entering.set()
                return bundle.predict_raw(raw[:1], feature_names=FEATURE_NAMES)

            with ThreadPoolExecutor(max_workers=1) as executor:
                with bundle.verified_batch(bundle.identity):
                    future = executor.submit(concurrent_prediction)
                    self.assertTrue(entering.wait(5))
                    with self.assertRaises(TimeoutError):
                        future.result(timeout=0.05)
                    result = bundle.transform_raw(raw[:1], feature_names=FEATURE_NAMES)
                    self.assertEqual(bundle.predict_transformed(result), full[:1])
                self.assertEqual(future.result(timeout=10), full[:1])
            self.assertEqual(bundle.verify_identity(bundle.identity), bundle.identity)
