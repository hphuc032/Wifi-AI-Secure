# AI-11 Predictor packaging design proposal

This proposal is for team review. No inference implementation, artifact loader, deployment bundle or shared-contract change is included.

## Preparation, packaging and G3

Project Plan §7 calls for packaging the model together with the preprocessor, schema, label mapping and metadata. Its acceptance section calls for model artifacts and metrics. The parallel matrix puts AI-10 in Wave 2.4, with G3 evidence that artifacts and metadata agree and results are reproducible. It puts AI-11 and APP-10 in Wave 3.1 after G2 and G3. The G3 checklist also calls for Predictor API, model artifact, model version, label mapping, output schema and evaluation evidence.

- **Preparation now.** Review this design, propose the manifest and agree on a test plan. Gates remain pending.
- **Candidate evidence for G3.** Once G1/G2 and the shared schema are verified, use AI-10 Validation evidence to select a candidate under the agreed protocol. Supply its versioned training artifact, preprocessor reference, mapping, evaluation report and Predictor API/schema evidence. Seek team agreement that a reviewed interface and candidate contract evidence suffice for the Predictor API item.
- **Formal AI-11 packaging and APP integration.** Start once G2 and G3 are accepted under that interpretation. Verify load-to-inference parity and package the approved candidate. If the team requires the fully packaged AI-11 Predictor as G3 evidence, the matrix has a dependency cycle. Ask the team to agree on the staged evidence or explicitly authorize a narrow packaging verification step before G3. The current Gate text remains authoritative.

## Inference boundary

1. At startup, inject the approved artifact loader and model by manifest. Validate format, expected versions, artifact origin and schema. Abort on failure and surface the reason to the caller. Never choose a mock because a trained bundle failed.
2. The DATA-owned entry point accepts raw input and transforms it exactly once with a fitted transformer. The transformer and feature schema must be tied to the bundle. A transformed-only entry point bypasses this stage and requires schema/preprocessing versions and ordered column names.
3. Validate width, exact feature order, declared dtypes and finite values before model invocation. Validate the schema even for an empty batch, then return an empty sequence. Reject mixed or ambiguous raw/transformed requests.
4. Inject a RF, XGBoost or FeedForward adapter from approved configuration. Decode any model-local class IDs through the verified mapping. Preserve row order, including duplicates. Validate that output size equals input size and that every canonical label belongs to the manifest.
5. Return one supervised PredictionRecord per row with `predicted_label`, `model_name` and `model_version`. Omit `confidence` or emit null according to S0. Only publish a numeric confidence when calibrated for that exact model version. Record the calibration method and evidence separately. Internal probabilities may support diagnostics.
6. Keep Isolation Forest as a separate per-row signal aligned by position. Its score increases with abnormality and has no probability interpretation. A separately versioned threshold uses strict `>`. Keep the classifier label when both signals exist. S0 must agree on an anomaly-only shape before a detector without a classifier can produce APP-facing records.

### DATA handoff

DATA supplies the approved raw schema and missing-value policy, fitted transform API, dependency compatibility, transformer ID/version/digest and trusted origin, and output names/order/dtypes. Supply canonical mapping and verified Normal label, dataset identity and split manifest, leakage audit, and Train-only fit evidence. Describe any separately fitted Normal-only transformer and its different version. Cross-check a small authorized fixture with expected transformed output and ensure no implicit reordering or fitting occurs during inference.

## Artifact manifest proposal

Use UTF-8 JSON with a versioned schema. All keys below are design fields subject to review.

| Section | Required information |
|---|---|
| Bundle | Format version, bundle ID, Git SHA, dependency/runtime versions, trusted source reference |
| Model | Name, immutable version identifying weights and schema, configuration, artifact format/file/SHA-256, model-local class encoding |
| Preprocessing | Fitted transformer version, format/file/SHA-256, input schema reference, output schema version and Train fit scope |
| Features and labels | Ordered feature names, dtypes and width, canonical class order, canonical label mapping, verified Normal label |
| Signals | Probability or anomaly score semantics, score direction and bounds if defined, calibration status and evidence reference |
| Threshold | Policy/version, comparator, threshold value, selection split, FPR budget and minimum Normal support, or explicit absence |
| Provenance | Dataset version, split manifest digest, seed, training configuration and evaluation report reference/digest, Validation metrics |

Propose XGBoost native JSON/UBJ, FeedForward architecture configuration with a weights-only state dict or approved tensor format, and version-pinned scikit-learn persistence for RF/Isolation Forest. Evaluate restricted-type serialization for scikit-learn. Use joblib/pickle only for verified trusted artifacts from an agreed producer and channel. Load PyTorch weights only from trusted provenance, with restricted weights-only loading where supported. A checksum detects byte changes, and does not authenticate a producer or make deserialization safe. Verify trust separately before any loader runs. A checksum, validation or version failure aborts loading. Keep binary artifacts out of Git and use a temporary directory for future synthetic round-trip tests.

## APP alignment and S0 checklist

Existing shared contract already specifies rows in order, canonical labels, optional confidence, independent anomaly score, and APP-owned event ID, timestamp and alert policy. APP-09 is an explicitly selected synthetic mock. APP-10 can inject a predictor with metadata and a transformed `FeatureBatch`, and checks model/schema/preprocessing versions, dtypes and output cardinality. The current DetectionEvent accepts APP-managed details but has no top-level anomaly score field. A persistence rule is still open.

- [ ] DATA + AI confirm RAW → transform → ordered numeric input, schema versions, dtypes, canonical order and Normal mapping.
- [ ] AI + APP confirm Predictor method shape, empty input, one record per row and one-to-one ordering across anomaly and classification.
- [ ] AI + APP confirm confidence absence encoding, calibration evidence, score direction/domain and standalone anomaly output.
- [ ] APP + AI agree on the DetectionEvent mapping, including where anomaly score, model version and threshold policy version persist and how they round-trip.
- [ ] APP + AI reconcile strict `>` with existing inclusive rules, including equality/tie behavior. Alert ownership remains with APP.
- [ ] All agree on artifact trust/registry, loader failure handling, telemetry, explicit mock provenance and no fallback.

## Test plan after authorization

| Area | Evidence required |
|---|---|
| Prediction order and labels | Distinct and repeated rows, nonalphabetic class order, model-local labels, empty batch, malformed output cardinality |
| Schema | Multiple widths and dtypes, swapped/missing/extra columns, nonfinite values, wrong schema/preprocessing/model version |
| Signals | Missing confidence, reject uncalibrated confidence, independent anomaly score, strict equality boundary, no inferred attack label |
| Artifacts | Trusted synthetic save/load in a temp directory, identical predictions/score order after round-trip, digest mismatch fails before deserialize, reject untrusted source |
| Transform and failures | Count one transform for raw and zero for transformed input; fit raises if called during inference; model/loader failure propagates with no mock fallback |
| Regression | Put sentinels in both Test slots, run AI-01–AI-10 plus new tests on Python 3.11.9 and 3.13.9 |
