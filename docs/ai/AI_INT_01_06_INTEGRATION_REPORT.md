# AI-INT-01–06 preparation

Experimental preprocessor follow-up: both DATA JSONs are now available and the experimental Predictor integration uses the official DATA load API. See [artifact identities and evidence](AI_EXPERIMENTAL_PREDICTOR_HANDOFF.md). Real PKL smoke remains blocked.

Base AI: `780208f9bf7a8eaa479448b5ed6ceb9a8b62b1f1`, the cumulative AI-10 code plus AI-11 design and S0 docs. Observed DATA #4 head: `50081665eb43c47d9e6edab2d5ef934c4e2ab310`. This ref documents the earlier synthetic CSV loader and preprocessing foundation. It does not establish a Feature Fusion handoff revision.

| Task | Evidence and remaining work |
|---|---|
| AI-INT-01 | Tested a provisional normalized JSON boundary. It checks v1.0, exact ordered feature names, float64, axis_16, unique canonical strings, codes 0–13, explicit Normal membership and a SHA-256 of input bytes. The official DATA JSON layout, digest and actual Normal label await the source file. |
| AI-INT-02 | Ordered float64 N×16 ndarray required. Single-row and empty batches have explicit shapes. Missing, extra, duplicate and reordered columns, invalid dtype and nonfinite values fail without coercion. axis_16 is excluded. Finite-only is a prototype policy pending DATA signoff. There is no transform or fit in the input validator. |
| AI-INT-03 | Synthetic codes round-trip across all 14 fixture labels. Normal fixture code 8 is deliberate and unrelated to the real mapping. RF, XGBoost and FeedForward use reversed canonical order in the smoke test to distinguish model probability-column position from DATA code. |
| AI-INT-04 | Compatibility preparation only. Existing DATA JSON preprocessing can emit an ordered matrix after an explicit fit. The smoke uses already-numeric synthetic input. FeedForward converts validated Python float rows to float32 internally. No official fitted Feature Fusion transform was found. |
| AI-INT-05 | **BLOCKED** for Block 50, 100 and 200. No local PKL or versioned provenance supplied. Zero real rows loaded, zero model fits on real rows and zero real metrics. |
| AI-INT-06 | Synthetic smoke emits one canonical record per input row with model name/version and no confidence or anomaly. APP adapter compatibility depends on matching artifact/schema/preprocessing versions. This is preparation, not a packaged Predictor or an event producer. |

The proposed normalized JSON keys are `mapping_version`, `feature_names`, `feature_dtype`, `label_field`, `label_mapping` (stringified numeric code to canonical string) and `normal_label`. Verify the official JSON and add an explicit translation if its layout differs. The byte digest identifies the exact input file and does not establish authenticity.

No official split, fitting, model selection or leakage remediation was performed. Block sizes are overlapping views pending DATA capture lineage and split decisions. See [handoff requirements](AI_DATA_HANDOFF_REQUIREMENTS.md).

## Regression evidence

Code SHA `26367f8d412041219d7214d67d4bcf285016a429`. AI unittest discovery passed 48/48 on Python 3.11.9 and 3.13.9. Combined temporary develop + DATA #4 + AI tree `391dc841477baeb95f08ae60f78563e6a1a6f9ca` passed 322 tests and 158 subtests under Python 3.11.9 with pytest 9.2.0 using pytest tests -q -p no:cacheprovider. pip check, compileall -q src tests and staged diff checks passed. The combined suite emitted OpenTelemetry and Starlette/HTTPX deprecation warnings. AI dependencies used NumPy 2.4.6, SciPy 1.16.3, scikit-learn 1.7.2, XGBoost 3.1.3 and PyTorch 2.8.0 CPU. APP regression is existing coverage; no new API/SQLite bridge was exercised with these 14-class records.
