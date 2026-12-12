# APP-12.2 · Experimental CSV replay contract

**Status:** APPROVED TO IMPLEMENT, subject to the implementation gates below.  
**Execution mode:** EXPERIMENTAL only.  
**Base:** `develop` after APP-12.1 PR #18 merge (`df4995d89a17412ebe790d4c1c00def3761b4170`).  
**Branch:** `feature/app-12-2-experimental-replay`.

This contract adds CSV → DATA → AI Predictor → SQLite replay integration. It does not establish G2, G3, or G4 and does not replace the existing APP-11 experimental inference API.

## 1. Scope and non-goals

- Reuse APP-12.1's bounded CSV validation rules and safe error behavior.
- Support explicitly declared `raw` and `prepared` input modes. Never infer a mode from headers.
- Validate the complete uploaded file before the first predictor call or DetectionEvent write.
- Process at most 256 data rows per batch.
- Persist replay provenance and row-to-event lineage.
- Support atomic batch commits, partial progress, and safe retry.
- Keep all records and UI labels explicitly EXPERIMENTAL.

Out of scope: official AWID3 compatibility beyond the specifically verified Zenodo v1-derived mapping, official Train/Validation/Test acceptance, official preprocessing state, production model readiness, and G2/G3/G4 acceptance.

## 2. CSV input contract

Shared APP-12.1 limits remain in force unless separately reviewed: 1 MiB maximum file, 10,000 data rows, 32 maximum columns, 16 KiB maximum physical line, and 256 rows per batch. Reject invalid UTF-8, malformed rows, missing values, NaN, positive/negative infinity, float overflow, and schema/order mismatch. Do not impute, coerce invalid values, or silently repair input.

### 2.1 Raw CSV

- Mode must be explicitly `raw`.
- Header must be exactly `feature_00` through `feature_15`, in that order.
- Exactly 16 feature columns; the declared CSV dtype is `float64` and every parsed value must be finite.
- `axis_16`, labels, and any non-feature columns are forbidden in inference input.
- Feature Mapping v1.0 must be verified against the supported Zenodo v1-derived AWID3 package. Do not generalize this mapping to arbitrary AWID3 exports.
- The mapping version and SHA-256 must match the trusted DATA mapping supplied/reviewed by Hoàng Phúc.
- DATA applies the verified preprocessing transform once to each raw batch. Never fit/refit preprocessing during replay.
- On retry of an uncommitted raw batch, re-read the immutable original raw rows and apply the transform once for that retry attempt. Never feed already-transformed rows back through the transform.

### 2.2 Prepared CSV

- Mode must be explicitly `prepared`.
- Feature names, order, dtype, and schema version must match the verified preprocessing state.
- The manifest must declare feature mapping version/checksum, preprocessing format version, preprocessing state SHA-256, fit-scope metadata, and the exact `float64` feature dtype.
- The declared state checksum and metadata must match the actual trusted state loaded for the predictor.
- Do not run DATA transform again. Prepared rows go directly to the predictor boundary after validation.
- The current state is EXPERIMENTAL. Its fit scope must be reported as declared by the verified state metadata; it must not be described as official Train-only.

### 2.3 Checksums and trusted metadata

Compute SHA-256 over the exact uploaded CSV bytes on the server. Do not trust a client-provided CSV checksum as the computed value; if the client supplies an expected checksum, compare it to the server-computed digest.

Mapping checksum, preprocessing-state checksum, and model-artifact identity must be checked against the actual trusted files/bundle loaded by the application. Caller-supplied strings alone are not verification. Missing or mismatched metadata is a hard rejection before inference.

The current `PredictorMetadata` boundary contains model name/version, feature schema version, preprocessing version, features, canonical labels, confidence calibration, and anomaly metadata. It does not by itself carry every replay requirement (mapping checksum, preprocessing state checksum/format/fit scope, artifact identity, training-source declaration). Add a typed replay/bundle manifest or extend the trusted metadata contract; do not silently assume these fields are already validated. Keep the existing APP-11 `POST /experimental/inference` request/response contract unchanged.

## 3. Provenance model

Persist provenance on `replay_runs`, including `execution_mode=EXPERIMENTAL` and a mode-derived transform policy (`TRANSFORM_ONCE_PER_RAW_BATCH` or `NO_TRANSFORM_FOR_PREPARED`), and link each committed DetectionEvent through `replay_event_rows`.

### Input provenance
- `replay_id`
- `input_source` (source descriptor only; never a filesystem path)
- `input_mode` (`raw` or `prepared`)
- server-computed CSV SHA-256
- total data-row count
- row index for each event

### Preprocessing provenance
- feature mapping version and checksum
- preprocessing format/version
- preprocessing state SHA-256
- fit scope and relevant state metadata
- whether DATA transform was applied (`raw`: yes; `prepared`: no)

### Model provenance
- model name and version
- model artifact identity (prefer verified artifact SHA-256)
- training source declaration
- training source evidence classification
- execution mode fixed to `EXPERIMENTAL`

`caller_attestation` means only that the caller declared the training source. It is not independent evidence and must never be displayed or stored as independently verified provenance. Keep declared values distinct from values verified against loaded artifacts.

## 4. SQLite schema and transaction boundary

Keep the approved two-table design:

### `replay_runs`

Store replay ID, input and preprocessing/model provenance, immutable input checksum, total rows, committed rows, status, timestamps, failed row index, and a safe error code. Store the validated bounded CSV payload in a private SQLite BLOB/staging field associated with the replay so later batches and retries consume the exact same bytes. Never expose the payload through API responses. Retain it while the replay is PARTIAL; remove it after COMPLETED or under an explicitly documented retention policy.

### `replay_event_rows`

- `replay_id`
- `row_index` (zero-based data-row index; header is excluded)
- `row_sha256` (SHA-256 of the exact physical CSV data-record bytes, including its line ending when present)
- `event_id`
- `batch_start` and `batch_size`, repeated on each row mapping to preserve the exact committed batch boundary for idempotent retry.

Constraints:
- primary key: `(replay_id, row_index)`
- unique: `event_id`
- foreign key from `replay_id` to `replay_runs`
- foreign key from `event_id` to `detection_events`

Enable SQLite foreign keys on every connection.

**Atomic batch rule:** write all DetectionEvents in a batch, all row mappings, and the replay progress/status update using one SQLite connection and one transaction. If any write fails, roll back the entire current batch. Earlier committed batches remain intact.

Do not implement batch writes by repeatedly calling the existing single-event `EventRepository.insert_event` / `EventService.create_event` path, because each call owns a separate transaction. Add a replay-specific repository operation that commits the batch atomically.

Use deterministic replay event IDs derived from `replay_id` and `row_index` (for example, `replay/<replay_id>/<row_index>`) or an equivalent uniqueness-safe strategy. Existing APP-11 event IDs and routes remain unchanged.

## 5. API contract

All new endpoints are experimental and require the configured experimental bearer authentication. Keep the current APP-11 inference endpoint unchanged.

### `POST /experimental/replays`

Accept the raw CSV bytes as `text/csv`. The explicit JSON replay manifest is supplied in `X-Replay-Manifest`; `Idempotency-Key` is a required 32-character lowercase hexadecimal value and is also the stable replay ID. No filesystem path or replacement feature rows are accepted.

- The server computes the CSV SHA-256.
- Validate the entire file, not just the first yielded batch. APP-12.1's iterator may yield valid batches before a later row fails; exhaust full validation before creating the replay or invoking inference.
- Verify all trusted mapping, preprocessing-state, and model-bundle metadata.
- Only after complete validation succeeds, create the replay run and retain the immutable bounded payload for subsequent batch requests.
- Repeating the create request with the same idempotency key, CSV checksum, row count, mode, source, and manifest returns the existing replay. Reusing the key with different input or provenance returns HTTP 409.
- Invalid CSV or metadata returns a safe 4xx response and creates no DetectionEvent. Do not invoke the predictor.
- Return replay ID, checksum, total rows, mode, status, and verified/declaration provenance fields (clearly distinguished).

The replay upload body is capped at 1 MiB by the experimental route guard, including streamed requests without a trustworthy Content-Length. The manifest header is capped at 8 KiB.

### `POST /experimental/replays/{replay_id}/batches`

Request body identifies `start_row` and `row_count`; `row_count` must be 1–256. Row indexes are zero-based and exclude the header. The server reads the requested rows from the immutable staged CSV; do not accept replacement feature rows from the client.

- Apply DATA transform once for a raw batch; skip transform for a prepared batch.
- Call the experimental Predictor once for the batch and preserve input/prediction order.
- Prepare all prediction/event data before opening the write transaction.
- Commit events, row mappings, and progress atomically.
- A fully committed batch replayed with the same row hashes and exact original batch boundary returns the existing events.
- `batch_start` and `batch_size` are persisted with row mappings; a retry with a different or partially overlapping boundary is rejected.
- After COMPLETED, the staged CSV BLOB is cleared. Since batch requests do not accept replacement CSV bytes, an exact completed-batch retry is resolved from the persisted row mapping and deterministic event IDs.
- Same `(replay_id, row_index)` with a different row hash returns HTTP 409.
- A partially overlapping batch is rejected; do not silently mix committed and uncommitted ranges.
- On a failed batch, return committed row count, failed start row, safe error code, and replay status. Do not expose raw CSV values or internal exception details.

### `GET /experimental/replays/{replay_id}`

Return replay status, total/committed rows, next uncommitted row, safe last error information, checksum, mode, and provenance. Do not return the staged CSV bytes.

## 6. Replay states and retry

Suggested states:
- `VALIDATED`: whole file and manifest passed validation; no batch committed yet.
- `RUNNING`: at least one batch committed and more rows remain.
- `PARTIAL`: a batch failed after earlier batches committed; retry is allowed.
- `FAILED`: failure occurred before any batch was committed; report the error and require an explicit retry/reset policy.
- `COMPLETED`: every data row has a committed event.

The first attempt processes rows in ascending order. `committed_rows` represents the contiguous committed prefix. A retry uses the same replay ID and starts at the first uncommitted row. Re-submitting an already committed complete batch with matching hashes and its exact original boundary returns the stored events. The create endpoint's idempotency key prevents a client retry after a lost response from creating a second replay run. A different hash for an existing row key is a conflict. Never deduplicate by feature content: identical observations at different row indexes are distinct events.

If the result of a SQLite commit is uncertain, query `replay_event_rows` and verify all row hashes for the batch before deciding whether to retry. Never blindly insert again after an ambiguous commit.

## 7. Batch execution sequence

1. Load the replay and verify the stored identity before any retry, including cached results. Load the staged CSV for pending work.
2. Parse the requested row range and compute row hashes from original record bytes.
3. Call the pinned ReplayExecution inside the synchronous bundle guard to produce a `FeatureBatch`. For raw mode it must call the verified DATA transform once; for prepared mode it must pass the already-prepared rows unchanged. It must never fit/refit.
4. Call the existing `ExperimentalInference.prepare_replay_events`, which uses PredictorAdapter once, validates output count/order/schema, and applies the existing APP AlertPolicy without writing.
5. Prepare all deterministic event IDs and replay details before opening the write transaction.
6. In one SQLite transaction, insert all events, row mappings, and updated replay progress/status.
7. Return the committed events and progress.

Inference/alert failure before step 7 writes no events for the batch. SQLite failure during step 7 rolls back the whole batch. Earlier committed batches remain available.

## 8. Required tests

- Raw CSV → verified DATA transform → Experimental Predictor.
- Prepared CSV → Experimental Predictor with no transform call.
- Exact raw 16-feature header/order/dtype; reject `axis_16`, labels, extra/missing/reordered columns.
- Prepared schema, format version, fit-scope metadata, and state checksum match/mismatch.
- Mapping checksum and model artifact identity match/mismatch.
- NaN/Inf and malformed CSV rejected.
- Late invalid row after one or more parser yields: full-file validation fails before predictor or event writes.
- 256-row batch order and final short batch.
- Predictor output count/order/schema validation.
- Atomic batch rollback on inference preparation and SQLite write failures.
- Earlier committed batches survive a later batch failure.
- Same replay ID + row index + row hash retry returns existing event without duplicates.
- Same replay ID + row index with a different hash returns 409.
- Ambiguous commit is resolved by querying DB before retry.
- Identical feature rows at different row indexes create distinct events.
- Event → replay → row index → CSV checksum → preprocessing/model provenance traceability.
- Existing APP-11 and APP-12.1 regression remains green.

## 9. Cross-team dependencies before implementation is considered complete

- **Hoàng Phúc / DATA:** provide and review the actual Feature Mapping v1.0 SHA-256, verified raw schema, preprocessing format/version, experimental state SHA-256, fit scope, and raw/prepared compatibility fixtures. Do not invent placeholder hashes.
- **Quốc Đạt / AI:** confirm the replay manifest fields against the loaded ExperimentalPredictor, model identity/artifact hash, mapping/state checksum checks, 256-row parity, and transform/refit boundary.
- **Tiến Đạt / APP:** implement replay storage/API/UI only against the reviewed DATA/AI manifest; preserve APP-11 and APP-12.1 contracts.

APP-12.2 remains EXPERIMENTAL even after all APP tests pass. G2, G3, and G4 are independent acceptance gates.


## 10. XGBoost-only runtime (EXPERIMENTAL)

Pass a server-owned `ReplayRuntimeConfig(artifact_path, manifest_path, mapping_path, state_path, policy)`
to `create_app(experimental_replay_runtime=..., experimental_inference_token=...)`.
Use Path objects and a matching APP AlertPolicy. The existing bearer-token rules apply.
The APP-11 predictor remains independent. Without replay configuration no AI loader is needed.
Use the xgboost profile and the [AI loader trust policy](../ai/AI_MODEL_ARTIFACT_LOADER.md).
Provision the approved manifest independently on read-only storage. APP cannot establish publisher
trust or filesystem permissions. No paths come from HTTP. Lifespan loads the approved synthetic
export once. Invalid configuration or dependencies disable replay execution (503), without fallback.
Changing the artifact or manifest on disk requires restart to reload and verify it.

Creation compares the caller declaration against the verified runtime. A declaration mismatch
returns 422. SQLite provenance_json stores the complete server-generated bundle_identity including
execution_mode privately. Creation and status responses retain the existing verified projection.
Pre-integration runs without a pin cannot be resumed or implicitly upgraded.

Every batch restores VerifiedBundleIdentity and verifies loaded weights, mapping, fitted state,
schema and fit scope before checking for already committed rows. A mismatch returns 409 with
detail.error_code BUNDLE_IDENTITY_MISMATCH and leaves status and progress unchanged. Restore the
original runtime to retry the exact range. The synchronous route holds one verified_batch guard
through transform, PredictorAdapter, alert evaluation and event preparation. The same bundle
performs transform_raw and predict. Prepared CSV bypasses transform after checking the declared
metadata and order against the pin and adapter. CSV values alone cannot prove their processing history.
Only a successful guard exit permits ReplayRepository.commit_batch to open its atomic transaction.
A late mismatch discards in-memory results. No fit or refit occurs in the replay service.

Run `python -m pytest tests/api/test_replay_runtime.py -q` in the combined XGBoost and APP environment.
Exports are disposable synthetic test data. External prefitted baselines are still required for
cross-version evidence. G2, G3 and G4 remain BLOCKED.

The staged CSV is retained while VALIDATED/RUNNING/PARTIAL so retries always read the same immutable bytes. The BLOB is set to NULL in the same transaction that completes the final batch; event mappings and row hashes remain. For a retry after completion, the API accepts only the exact original batch boundary and returns the stored events; the batch endpoint does not accept alternate row data.

`caller_attestation` and `training_source_declared` remain caller declarations. The verifier does not promote them to independent training-source evidence.
