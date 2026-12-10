# Experimental replay model identity

## Scope and outcome

AI implementation and tests are in commit `9abd3fd8e8061c6c8496e34704a70d5d911e8ace`. APP reference is `ad9813963a7657c7d0d9640c75717826a44ec2c1`. The AI verifier can reject a changed artifact, preprocessing state or mapping before prediction. APP must still wire the verifier into each replay operation. The existing APP-11 PredictorMetadata and prediction records retain their current shape.

## Identity and trust

`VerifiedBundleIdentity` is frozen and includes model name/version, model SHA-256, mapping version/SHA-256, preprocessing format/version/SHA-256, fit scope, feature schema version and execution mode. The existing APP field `model_artifact_sha256` carries an **AI loaded-state digest**, version `wifi-ai-loaded-model-v1`, for this preparation. It must not be compared with a hash of an arbitrary serialized file. Agree on the digest representation before treating this as the shared wire contract.

`loaded_model_sha256` hashes a versioned prefix and length-prefixed fields. Metadata is sorted compact JSON. Numeric arrays include dtype and shape, and are serialized as little-endian contiguous bytes. RF hashes the ordered trees' node fields and values, excluding structured padding, plus backend classes. XGBoost hashes native UBJ and prediction-relevant class/missing/iteration metadata. FeedForward hashes network structure and ordered state tensors, including buffers. All three bind fitted provenance and the adapter's live feature/class order. Pin backend versions when publishing experimental identities. The format does not promise stable digests across backend/runtime upgrades.

The trusted deployment configuration must supply the expected full identity before binding. Generate the digest from an approved fitted instance in a controlled environment and publish that digest through an independent trusted configuration channel. A caller-provided digest, attested training source or self-consistent request manifest supplies no independent approval. Model version is still a configured identifier. The digest does not prove training lineage. AI's existing synthetic attestation remains a declaration.

The load path uses DATA's existing loaders on the same bytes whose LF-normalized hashes were verified. At verification time the mapping and state files are checked again, and the processor's live fitted state and model provenance are compared against their load-time snapshots. The wrapper also checks before prediction and after inference before releasing records. In a trusted process, configure a single bundle instance for verification and inference and keep it private from external mutation. The implementation is an integrity check for trusted application objects, with no hostile-memory or arbitrary-code integrity guarantee. Do not hot-swap a predictor in the middle of a replay.

## Handoff to APP

1. At startup, build a `VerifiedBundleIdentity` from trusted configuration and call `VerifiedReplayBundle.load(mapping_path, state_path, model=fitted_model, expected=trusted_identity, model_training_source="synthetic")`. Use the same returned bundle as the predictor when constructing `ExperimentalInference`. The model is already fitted. This API does not deserialize a model or call fit.
2. At replay creation, call `bundle.verify(trusted_identity)`. Return its `app_provenance()` to the APP verifier protocol and compare it with the caller's manifest using the existing APP route check. Persist the full typed identity, including `execution_mode`, with the replay. Never construct the trusted expected identity from request fields.
3. Before any batch and before retry, reconstruct the pinned identity from the stored verified fields and execution mode, then call `bundle.verify(pinned_identity)` on the exact instance that will predict. Fail closed before transform, prediction and persistence. Preserve prior committed rows. A retry of a committed batch can return the existing events after verification and must not rerun prediction. Uncommitted retries use the existing DATA and APP raw/prepared boundaries.
4. Keep event commit atomic using the APP replay repository. Do not implement authentication, endpoint or SQLite changes in AI. Decide safe HTTP mismatch mapping with APP, for example 409 with a bounded error code. A test at the actual endpoint must create a replay with bundle A, commit one batch, inject bundle B with the same name/version, and prove the next request leaves the committed prefix intact.

## Regression scope

RF, XGBoost and FeedForward reuse the existing experimental synthetic fixtures. Tests check digest stability, wrong metadata, changed mapping and state files, live state mutation, changes to weights/estimator state without updating public identity, and replacement bundle rejection for batch two and retry. A persistence spy and a predictor spy show the application boundary can reject before either call. Existing APP replay repository and inference suites provide separate persistence regression coverage. APP has not been wired to the new interface in this commit. Official training, G3 and G4 remain outside scope.

The isolated combination of the exact APP and AI commits produced tree `0dc290be5fe33904bac83f799a08cb68ee59e86b`. On Python 3.11.9, the following suite returned **189 passed, 188 subtests passed, exit 0**. Two existing deprecation warnings came from OpenTelemetry and Starlette/HTTPX.

```powershell
git merge-tree --write-tree ad9813963a7657c7d0d9640c75717826a44ec2c1 9abd3fd8e8061c6c8496e34704a70d5d911e8ace
python -B -m pytest tests/models tests/api/test_experimental_replay.py tests/api/test_replay_repository.py tests/api/test_experimental_inference.py tests/api/test_data_predictor_bridge.py tests/api/test_predictor_integration.py tests/app/test_csv_replay.py -q -p no:cacheprovider
```
