# APP-12.2 experimental Predictor readiness

Code `9db4bcf8c16659e411a5c1a22d2d85a28d09488b`. Combined tree `b50961bb3bab718ea21ca6c14401434412685ae3` combines AI with APP-12.1 PR #18 at `0ecccf85e4f9ea59b2d617fa536ab9d99de621c7`, based on develop `3011608b673731ccb35a7755dc035614c61885f2`.

## Findings and boundary

- Previously the wrapper advertised synthetic training and accepted an arbitrary model name. The current wrapper requires an explicit synthetic training attestation from the trusted caller. It binds model name, fit seed, feature schema and class order to the adapter's existing evaluation provenance and rejects changed provenance during inference. Current adapters do not carry dataset lineage or a weights digest. The caller assigns model version and must bind it to the actual run or artifact. This is preparation, not an authenticated model manifest or proof against a same-metadata refit.
- DATA loads the same bytes that pass each LF digest check, using temporary copies and the existing DATA loaders. The mapping and experimental state stay on the identities in the Predictor handoff.
- APP-12.1 has an explicit synthetic schema and yields chunks of 256, preserves duplicate rows/order and rejects header-only CSV. AI accepts an empty typed batch as an empty result. The compatibility test supplies an explicit 16-float fixture schema to the parser and checks exact row reconstruction. The UI's default two-column fixture remains separate.
- For raw replay, call DATA transform once, then use the existing bridge and versioned APP FeatureBatch. For already-prepared replay, do not transform again. Do not silently infer input mode from the header. CSV rejects NaN while DATA can impute it for raw matrix inference. Any change to CSV missing-value semantics needs APP/DATA agreement. Keep model training and input provenance distinct. Optional confidence and anomaly remain absent.
- APP commits events one at a time. Validation/prediction failures before writes leave zero events; storage failures can leave a committed prefix. A CSV iterator may already have emitted prior chunks before discovering a later invalid row. APP-12.2 needs an explicit choice between validating the whole bounded input before writing and reporting partial progress. Preserve committed IDs and reconcile uncertain outcomes before retry. No idempotency or transaction change was made.

Tested 0, 1, 16, 255, 256, 257 and 1,024 rows for RF, XGBoost and FeedForward. Per-row input reconstruction and output count/order agree across full-batch, prepared APP adapter and chunked inference. At 257 the final batch has one row. Tests assert one transform per raw batch and zero additional transforms for prepared input, forbid fit/fit_transform, and compare DATA state and fitted estimator state before/after. Existing APP regression verifies validation, failure and persistence behavior.

## CPU synthetic benchmark

Python 3.11.9, NumPy 2.4.6, SciPy 1.16.3, scikit-learn 1.7.2, XGBoost 3.1.3, PyTorch CPU 2.8.0. Default CPU settings for the adapters, 5 warm-up and 25 measured calls per cell. P95 uses nearest rank. Inference includes prepared-state validation and record assembly. Throughput is rows divided by median inference time. No API, CSV parsing or persistence is timed. The combined suite was running concurrently on the same host, so timing is indicative only.

| Model | Rows | Transform median / P95 ms | Inference median / P95 ms | Rows/s |
|---|---:|---:|---:|---:|
| RF | 1 | 0.293 / 0.315 | 2.317 / 3.690 | 432 |
| RF | 16 | 0.397 / 0.606 | 2.564 / 3.281 | 6,240 |
| RF | 256 | 4.547 / 6.986 | 7.669 / 11.293 | 33,383 |
| RF | 1024 | 19.339 / 27.710 | 22.389 / 29.646 | 45,736 |
| XGBoost | 1 | 0.161 / 0.221 | 0.432 / 0.781 | 2,314 |
| XGBoost | 16 | 0.740 / 0.836 | 1.128 / 1.462 | 14,181 |
| XGBoost | 256 | 4.226 / 7.778 | 6.252 / 9.385 | 40,950 |
| XGBoost | 1024 | 18.670 / 23.892 | 28.411 / 35.987 | 36,043 |
| FeedForward | 1 | 0.163 / 0.271 | 0.334 / 0.613 | 2,994 |
| FeedForward | 16 | 0.421 / 0.745 | 0.526 / 0.741 | 30,395 |
| FeedForward | 256 | 4.880 / 6.203 | 3.143 / 4.557 | 81,443 |
| FeedForward | 1024 | 21.412 / 29.337 | 13.045 / 16.326 | 78,499 |

Model fits and benchmark input are synthetic. PKL and official Test are outside this run. Official split, Train state, verified model bundle and G2/G3/G4 remain open.

## Regression evidence

Baseline probe at 0f116ff accepted an unfitted RF with name wrong and reported synthetic while fitted_seed was None. The new integration regression rejects mismatched names, missing synthetic attestation and changed fit metadata. Targeted pytest produced 1 passed and 24 subtests for the three model paths, exit 0.

Python 3.11.9 combined `pytest tests -q -p no:cacheprovider -rs`: 635 passed, 3 skipped for missing WIFI_ZENODO_ROOT, and 182 subtests passed. Both OpenTelemetry and Starlette/HTTPX emitted existing deprecation warnings. pip check, compileall and git diff --cached --check passed. Python 3.13.9 AI-only unittest discovery: 48 passed and 1 skipped because the combined DATA/APP snapshot is required. All test commands exited 0.
