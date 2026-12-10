# Experimental DATA–AI preprocessor integration

## Current implementation

The blockers below describe the earlier audit. The confirmed DATA mapping and state are now available on develop. The AI predictor calls DATA's own mapping and state load APIs and interoperates with the existing APP bridge. See [experimental Predictor handoff](AI_EXPERIMENTAL_PREDICTOR_HANDOFF.md) for artifact identities, commands and test evidence.

## Artifact availability

| Item | Observation |
|---|---|
| DATA ref | `origin/feature/data-pipeline` at `50081665eb43c47d9e6edab2d5ef934c4e2ab310`. This is the observed DATA ref, with no verified Feature Fusion handoff SHA. |
| Official `feature_mapping.json` | Absent from project workspace and fetched refs. No checksum, verified version, actual Normal label or 14-class decoding evidence. |
| `preprocessing_state.experimental.json` | Absent from project workspace and fetched refs. No checksum, state version, fitted parameters or fit provenance to inspect. |
| PKL smoke | Blocked for Block 50, 100 and 200. Zero real rows loaded. |

The DATA branch documents a synthetic CSV preprocessing foundation. Its JSON load API supports an expected schema; its transform exposes an ordered float matrix. The official experimental artifact has not been inspected against that API. Raw/transformed schema parity, missing/nonfinite policy and experimental fit scope remain unverified. The existing provisional AI normalized reader and synthetic RF, XGBoost and FeedForward checks remain intact.

Production-shaped integration remains blocked. There is no evidence that the requested experimental state can load, that the transformed schema matches the model, or that the official 14 labels decode correctly. No transform, fit, fit_transform, or before/after state immutability check was run on that artifact. Resume with the exact DATA ref, both JSON files, their digests, provenance and the approved load example. Validate raw and transformed schemas independently, call transform once on raw input, and preserve the original code/class name in separate provenance until S0 approves any shared record change.

## Fresh regression

AI baseline 51db28eca60b01878f270d923a21704214ef821e. Combined develop 15d0b92342464b9c498a484c0ea1a1107cbad300 + DATA + AI snapshot tree 02f13c11d48a2887e356dacaa75b7ee38c041f5d. Python 3.11.9 pytest tests -q -p no:cacheprovider passed 383 tests (285 APP, 50 DATA, 48 AI), plus 158 subtests, exit 0. compileall -q src tests and pip check exited 0. The two warnings were OpenTelemetry and Starlette/HTTPX deprecations. Python 3.13.9 unittest discover -s tests/models passed 48 tests, exit 0. Test stack: pytest 9.2.0, NumPy 2.4.6, SciPy 1.16.3, scikit-learn 1.7.2, XGBoost 3.1.3 and PyTorch CPU 2.8.0. These results cover the existing synthetic preparation and regression suite.
