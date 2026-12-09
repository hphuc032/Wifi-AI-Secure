# AI-10 synthetic comparison preparation

AI-10 standardizes a Validation comparison before the verified AWID3 schema, split and preprocessing handoff. This workflow provides evidence on synthetic data. Formal model selection is pending.

## Run

Use Python 3.11.9 and the AI preparation dependencies. The run records installed versions, code SHA, ordered feature names, canonical label mapping, Normal label, model configuration, split row IDs and class counts. The model version string identifies the prototype code revision. Fixture and seed identify the fitted run within that revision. No model is persisted.

```powershell
$env:PYTHONPATH = ".;tests/models"
$sha = git rev-parse HEAD
python -m run_ai10_experiment --git-sha $sha --json "$env:TEMP/ai10-validation.json" --markdown "$env:TEMP/ai10-validation.md"
python -m unittest discover -s tests/models
```

JSON contains per-run and per-class metrics, confusion matrices, threshold and provenance. Markdown contains mean and population standard deviation across seeds. Metrics and Markdown are reproducible within the same dependency/runtime stack. Timing is recorded as one Validation batch smoke measurement, with no warm-up or percentile claim. Fit time includes checkpoint selection for FeedForward. Inference times include probability generation and canonical argmax for classifiers, and score generation for Isolation Forest. Artifact size is null.

## Protocol

The fixtures use five ordered float features and seeds 42, 73 and 109. Counts are listed in canonical order Attack A, Normal, Attack B.

| Fixture | Train counts | Validation counts |
|---|---|---|
| Separated | 36 / 96 / 24 | 28 / 72 / 20 |
| Overlap | 36 / 96 / 24 | 28 / 72 / 20 |
| Imbalanced | 20 / 144 / 8 | 16 / 96 / 8 |

Every model uses the same split inputs within each fixture and seed. Isolation Forest receives only the Normal Train subset of that input. It selects the smallest observed Normal Validation score with empirical FPR at or below 0.05, then flags values strictly above it. All fixtures require at least 50 Normal Validation rows. The official budget and support remain open. The FPR on the same Validation observations is descriptive. FeedForward selects its checkpoint on Validation Macro F1 with loss as tie-breaker. Configurations are fixed from the existing adapters. The runner does not generate or accept a Test split.

- **Multiclass.** Random Forest, XGBoost and FeedForward use canonical argmax. Report accuracy, macro precision/recall/F1, weighted F1, per-class and confusion matrix, Normal FPR and one-vs-rest ROC/AP when eligible.
- **Binary.** All four models use the same Normal-vs-Attack truth. Classifier binary decisions collapse the canonical argmax label to Normal or Attack. Classifier ranking scores sum the non-Normal probability columns and are uncalibrated. Isolation Forest decisions use its own threshold and ranking uses its independent anomaly score. The binary results reflect those distinct operating points.

## Handoff

S0 needs a confirmed feature and dtype order, mapping and Normal label, fitted preprocessor/version, Predictor input/output shape, optional calibrated confidence, anomaly persistence location, and model and threshold provenance. APP-09 MockFeatureBatch is separate from APP-10's metadata-based injection interface. APP-10 can validate a prediction-level anomaly score and its metadata. The DetectionEvent schema still requires a persistence decision. APP-08's inclusive comparisons also need reconciliation with this strict threshold. AI-11 needs agreed DATA schema/preprocessor and artifact/evaluation evidence from G2/G3 before packaging a real predictor.
