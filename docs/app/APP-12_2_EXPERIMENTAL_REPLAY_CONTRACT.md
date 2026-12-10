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
- Header must be exactly `feature_00` through `feature_15), in that order.
- Exactly 16 feature columns; numeric representation is finite float64/binary64.
- `axis_16`, labels, and any non-feature columns are forbidden in inference input.
- Feature Mapping v1.0 must be verified against the supported Zenodo v1-derived AWID3 package. Do not generalize this mapping to arbitrary AWID3 exports.
- The mapping version and SHA-256 must match the trusted DATA mapping supplied/reviewed by Hoàng Phúc.
- DATA applies the verified preprocessing transform once to each raw batch. Never fit/refit preprocessing during replay.
- On retry of an uncommitted raw batch, re-read the immutable original raw rows and apply the transform once for that retry attempt. Never feed already-transformed rows back through the transform.

### 2.2 Prepared CSV

- Mode must be explicitly `prepared`.
- Feature names, order, dtype, and schema version must match the verified preprocessing state.
- The manifest must declare feature mapping version/checksum, preprocessing format version, preprocessing state SHA-256, and fit-scope metadata.
- The declared state checksum and metadata must match the actual trusted state loaded for the predictor.
- Do not run DATA transform again. Prepared rows go directly to the predictor boundary after validation.
- The current state is EXPERIMENTAL. Its fit scope must be reported as declared by the verified state metadata; it must not be described as official Train-only.

### 2.3 Checksums and trusted metadata

Compute SHA-256 over the exact uploaded CSV bytes on the server. Do not trust a client-provided CSV checksum as the computed value; if the client supplies an expected checksum, compare it to the server-computed digest.

Mapping checksum, preprocessing-state checksum, and model-artifact identity must be checked against the actual trusted files/bundle loaded by the application. Caller-supplied strings alone are not verification. Missing or mismatched metadata is a hard rejection before inference.

The current `PredictorMetadata` boundary contains model name/version, feature schema version, preprocessing version, features, canonical labels, confidence calibration, and anomaly metadata. It does not by itself carry every replay requirement (mapping checksum, preprocessing state checksum/format/fit scope, artifact identity, training-source declaration). Add a typed replay/bundle manifest or extend the trusted metadata contract; do not silently assume these fields are already validated. Keep the existing APP-11 `POST /experimental/inference` request/response contract unchanged.

## 3. Provenance model

Persist provenance on `replay_runs`, and link each committed DetectionEvent through `replay_event_rows`.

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

Accept a bounded CSV upload plus an explicit replay manifest containing `input_mode` and the mode-specific schema/preprocessing declarations.

- The server computes the CSV SHA-256.
- Validate the entire file, not just the first yielded batch. APP-12.1's iterator may yield valid batches before a later row fails; exhaust full validation before creating the replay or invoking inference.
- Verify all trusted mapping, preprocessing-state, and model-bundle metadata.
- Only after complete validation succeeds, create the replay run and retain the immutable bounded payload for subsequent batch requests.
- Invalid CSV or metadata returns a safe 4xx response and creates no DetectionEvent. Do not invoke the predictor.
- Return replay ID, checksum, total rows, mode, status, and verified/declaration provenance fields (clearly distinguished).

Implementation note: use a bounded multipart upload if the repository's dependency set supports it; otherwise choose an equally bounded transport. Check for `python-multipart` before adding a new dependency. Never accept a filesystem path from the caller.

### `POST /experimental/replays/{replay_id}/batches`

Request body identifies `start_row` and `row_count`; `row_count` must be 1–256. Row indexes are zero-based and exclude the header. The server reads the requested rows from the immutable staged CSV; do not accept replacement feature rows from the client.

- Apply DATA transform once for a raw batch; skip transform for a prepared batch.
- Call the experimental Predictor once for the batch and preserve input/prediction order.
- Prepare all prediction/event data before opening the write transaction.
- Commit events, row mappings, and progress atomically.
- A fully committed batch replayed with the same row hashes returns the existing events.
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

The first attempt processes rows in ascending order. `committed_rows` represents the contiguous committed prefix. A retry uses the same replay ID and starts at the first uncommitted row. Re-submitting an already committed complete batch with matching hashes returns the stored events. A different hash for an existing row key is a conflict. Never deduplicate by feature content: identical observations at different row indexes are distinct events.

If the result of a SQLite commit is uncertain, query `replay_event_rows` and verify all row hashes for the batch before deciding whether to retry. Never blindly insert again after an ambiguous commit.

## 7. Batch execution sequence

1. Load the replay and immutable staged CSV.
2. Parse the requested row range and compute row hashes from original record bytes.
3. For raw mode, call the verified DATA transform once on the original raw batch. For prepared mode, pass the already-prepared rows unchanged.
4. Verify the resulting feature names/order/dtype and preprocessing/model checksums at the AI boundary.
5. Call PredictorAdapter once; require exactly one prediction per input row and preserve order.
6. Evaluate alert policy and prepare DetectionEvents.
7. In one SQLite transaction, insert all events, row mappings, and updated replay progress/status.
8. Return the committed events and progress.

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
