# Experimental Predictor handoff

Use the artifacts in `data/processed/awid3_feature_fusion/` at develop `3011608b673731ccb35a7755dc035614c61885f2`. The mapping was introduced at `7ffc351e00366363fef6f97cce29ba21f955038c` and the state at `a8f866e0046c7d79dbaf2922947f2d3f6b7faf95`.

| Artifact | SHA-256 with LF convention |
|---|---|
| `feature_mapping.json` | `eb5f6d9095ab56f5c6a8308bd27c42b60727ad2e028238b2a63814ee0459ad6c` |
| `preprocessing_state.experimental.json` | `18301043631bbb027efeec0283a73233a021a1e3246c456f9b1064a26cc80516` |

Digest verification normalizes checkout CRLF only. The source files are unchanged. Mapping v1.0 covers Zenodo v1 and 16 ordered float64 features. The state is format 2, fit on 50 rows with scope EXPERIMENTAL. Mean imputation treats NaN as missing, min-max scaling uses the recorded state, and invalid values including Inf are rejected. Shape and feature order are verified both before and after transform.

```python
from src.models.experimental_predictor import ExperimentalPredictor

predictor = ExperimentalPredictor.load(
    mapping_path, state_path, mapping_digest=expected_mapping_sha256,
    state_digest=expected_state_sha256, model=synthetic_fitted_classifier,
    model_name="random_forest", model_version="synthetic-experimental-v1",
    model_training_source="synthetic",
)
records = predictor.predict_raw(float64_matrix, feature_names=raw_order)
same_records = predictor.predict_transformed(data_transform_result)
```

APP can use `PredictorMetadata.model_validate(predictor.metadata)` and supply `predictor` to the existing adapter. Prepare the DATA TransformResult with `DataPredictorBridge` in technical mode. APP-12 may replay already-prepared rows into its experimental entry point or transform raw input once before creating a batch. The positional `predict(rows)` method is for the APP protocol after APP has validated batch names/version. Records omit confidence and anomaly. Label names follow `class_names` from DATA. `decode_data_code` returns original code string and class name, and `encode_label` reverses it. Model probability column order follows the model's own class order. `provenance(inference_input_source=...)` exposes the separate artifact digests, ordered schema and synthetic training scope without adding fields to APP records.

Test with `python -m pytest tests/models/test_experimental_predictor.py -q` or run `python -m pytest tests -q -p no:cacheprovider -rs` in a combined DATA/AI/APP snapshot. The integration test uses the two actual JSONs, validates all 14 labels, spies on raw and transformed calls, blocks fit/fit_transform during inference, and checks state equality across batches. RF, XGBoost and FeedForward are fitted on transformed synthetic rows. APP receives their actual predictions and the test checks SQLite-backed readback. It does not require PKL or Test. Three real PKL blocks remain blocked without trusted local input. G2/G3, official bundle, calibration and official E2E remain pending.

## Executed regression

Code commit e8df2fa9725979e3e816a061a93c0ccb8674bffa, combined snapshot tree abb2f028416ac32d542c029d555ffec88b340aeb. Python 3.11.9: 608 passed, 3 skipped for missing WIFI_ZENODO_ROOT and 161 subtests passed (exit 0). pip check and compileall exited 0. Two known OpenTelemetry and Starlette/HTTPX deprecation warnings. Python 3.13.9 AI-only unittest discovery: 48 passed and 1 skipped (combined snapshot required), exit 0.
