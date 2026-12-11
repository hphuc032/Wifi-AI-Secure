# AI-09 Isolation Forest preparation

This synthetic prototype fits scikit-learn Isolation Forest on already transformed Normal Train rows. The caller supplies the Normal canonical label and ordered feature schema. Training validates both splits, filters Train by that label and passes only the filtered rows to the estimator. It fits no preprocessor and accepts no Test data. For actual DATA handoff, verify the Normal label and the version and fit scope of the fitted transformer. A dedicated Normal-only Train transformer remains a proposal if preprocessing learns statistics.

The score is `-score_samples(x)` and increases with abnormality. It has no normalized API range, and is neither a probability nor confidence. sklearn `decision_function` subtracts `offset_` from its own raw score, and sklearn's built-in decision uses that offset. This prototype does not use that decision. It flags scores strictly greater than the separately selected threshold. The anomaly flag does not assign an attack category.

## Synthetic threshold policy

With target FPR 0.05 and minimum Normal Validation support of 50 for the experiments, select the smallest observed Normal Validation score whose strictly greater scores account for no more than 5% of Normal observations. Equal scores land on the Normal side. Missing or insufficient Normal Validation blocks threshold selection. Missing Attack Validation permits Normal calibration but leaves Attack recall, F1, FNR, ROC-AUC and AP unavailable. Precision is unavailable when no row is flagged. The report includes a descriptive exact binomial interval for counts at the selected threshold. Because the same Normal Validation data selects the threshold, this interval is not independent evidence of the deployed FPR. Team approval is required for the actual FPR budget, minimum support and protocol.

## Experiments

Use Python 3.11.9, scikit-learn 1.7.2, NumPy 2.4.6 and SciPy 1.16.3. Run from the repository root with `python -m unittest discover -s tests/models` and `python -m tests.models.run_ai09_experiment --git-sha <full Git SHA>`. If the local environment does not resolve the tests directory as a namespace package, add the repository and `tests/models` to the import path and run `python -m run_ai09_experiment --git-sha <full Git SHA>`.

Both fixtures use three features and 100 trees with seed 42. The estimator receives 180 Normal Train rows. Fifty Attack Train rows are excluded. Validation contains 100 Normal and 50 Attack rows. The fixtures share Normal observations and differ in the Attack distribution. The runner does not generate a Test split. The regression suite also places sentinels in both Test slots of the existing AI fixture handoff and checks the exact rows passed to sklearn.

| Fixture | Threshold | Confusion matrix (true rows, predicted columns) | Precision | Recall | F1 | FPR | FNR | ROC-AUC | AP |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Separated | 0.538806 | `[[95,5],[0,50]]` | 0.9091 | 1.0000 | 0.9524 | 0.0500 | 0.0000 | 1.0000 | 1.0000 |
| Overlap | 0.538806 | `[[95,5],[28,22]]` | 0.8148 | 0.4400 | 0.5714 | 0.0500 | 0.5600 | 0.8410 | 0.7203 |

Normal scores have minimum 0.3784, mean 0.4593 and maximum 0.6160. Separated Attack scores have minimum 0.6502, mean 0.7009 and maximum 0.7074. Overlap Attack scores have minimum 0.4289, mean 0.5348 and maximum 0.6420. In one run, fit took 146/173 ms and scoring one 150-row batch took 5.7/11.5 ms (separated/overlap). These times are smoke measurements. The binary metrics are reported separately from classifier Macro F1.

## APP-09/10 handoff proposal

After G2/G3 and AI-11, preserve feature order, transformed dtype, fitted preprocessor version, one score per row and Isolation Forest model/version in the bundle. For a combined predictor, leave `predicted_label` owned by the classifier and carry the independent `anomaly_score` and its metadata. For an anomaly-only predictor, agree on a separate output or a shared canonical representation at S0 before emitting records. Omit confidence unless a separate approved calibrated source supplies it. APP-10 already supports anomaly direction and optional bounds at the prediction boundary. S0 must decide how the score, model version and threshold/policy provenance reach DetectionEvent. APP-08 must also agree on a strict-boundary policy because its existing anomaly rule supports inclusive comparisons.

### Kết quả inference AI nội bộ

`detect(features, feature_names=..., threshold=...)` trả tuple `AnomalyResult(anomaly_score, is_anomaly)` theo thứ tự input. Score là âm của sklearn score_samples. Giá trị lớn hơn chỉ mức bất thường cao hơn. Quyết định dùng score > threshold. Ngưỡng phải hữu hạn và bước chọn threshold chỉ dùng Normal Validation. `predict` giữ giao diện tuple boolean hiện tại. Kết quả anomaly không có class prediction hoặc confidence.
