# Wave 2.1–2.3 synthetic evaluation và AI-10 preparation

AI base 903c873de4c09c9ecf21b259836be2ca3ce12e7a. Develop đã fetch 023ee0edbd6e81444df0f04bb87b1ad4ec1a9185. Matrix và interface contract không đổi từ develop df4995d. Snapshot thử nghiệm dùng APP/DATA ad981396 và AI worktree overlay. Toàn bộ Train/Validation của đánh giá và benchmark là synthetic, không dùng AWID3 hoặc Test. RF benchmark chỉ fit/predict trong bộ nhớ. Secure artifact loading RF vẫn FAIL và không được dùng để tích hợp.

## Phạm vi và kết quả

| Task | Bằng chứng |
|---|---|
| AI-07 XGBoost | Tái sử dụng pipeline Train/Validation, score columns theo canonical class order và native UBJ. Test predictor và round-trip thuộc snapshot dùng Torch CPU 2.10.0 và skops 0.16.0. |
| AI-08 FeedForward | Tái sử dụng CPU tensor float32, validation checkpoint và state_dict. Pipeline/test kiểm finite values, shape, logits/probability alignment và batch. |
| AI-09 Isolation Forest | Normal-only Train, threshold trên Normal Validation, so score > threshold. API AI trả anomaly score và boolean, giữ predict boolean. Không trả confidence hoặc class attack. |
| AI-04 Evaluator | Dùng chung accuracy, precision/recall/F1 macro, weighted F1, per-class và confusion matrix. Unit test hiện có so công thức và orientation. Latency smoke cũ được ghi riêng với benchmark mới. |
| AI-10 prep | 3 fixtures × 3 seeds × 3 classifier. 27 run batch giữ đúng label parity. Max absolute delta của probabilities full/chunk nhỏ hơn 1e-6 trong toàn bộ run. Không xếp hạng hoặc chọn final model. |

### Cấu hình và cách đo

Python 3.11.9 Windows CPU, NumPy 2.4.6, scikit-learn 1.7.2, SciPy 1.16.3, XGBoost 3.1.3, Torch 2.10.0+cpu. RF 64 cây/depth 12. XGBoost 64 cây/depth 4, learning rate 0.1, CPU hist. FeedForward hai hidden layers 32/16, BatchNorm, dropout 0.1, learning rate 0.01, tối đa 40 epochs, patience 6 và batch Train 16. Isolation Forest 100 cây, max_samples auto, contamination auto, FPR mục tiêu 0.05. Mỗi split có thứ tự feature/class chung và row IDs rời nhau. Validation metrics dùng hàng gốc của mỗi fixture. Timing dùng 513 hàng lặp từ Validation, chunk 256+256+1, warm trước, 5 lượt predict-only. Min/median/max theo wall time của cả ba chunk. Số đo không gồm fit, preprocessing hoặc I/O và không đại diện tốc độ APP.

### Regression và blocker

`pip check` và `compileall` exit 0. `pytest tests/models --ignore=tests/models/test_artifact_cross_version.py` đạt 51 tests, 190 subtests, fail một subtest đã biết ở RandomForest secure artifact loader. File cross-version thuộc dependency patch đang review và không nằm trong commit Wave 2. Số đo bên dưới là bằng chứng synthetic, trong đó XGBoost và FeedForward round-trip cũng được xác minh ở lượt cross-version trước. G2 vẫn BLOCKED, G3 chưa nghiệm thu, secure RF loading vẫn FAIL, APP startup do Tiến Đạt xử lý riêng.

Tái lập từ snapshot kết hợp với PYTHONPATH trỏ tới repo root:

```powershell
python -B tests/models/run_ai10_experiment.py --git-sha 903c873de4c09c9ecf21b259836be2ca3ce12e7a --json <scratch>/wave2-synthetic.json --markdown <scratch>/wave2-synthetic.md --benchmark-repeats 5
```

Đầu ra JSON chứa score metrics, confusion matrix và per-class report theo từng seed, checkpoint, cấu hình và mẫu latency. Phần dưới là bản tổng hợp từ lần chạy. Phạm vi review đề xuất gồm một PR AI-09 cho interface anomaly và một PR AI-10 bổ sung harness/evidence. AI-04, AI-07 và AI-08 đã có baseline preparation, không tạo diff lặp.

Cells show mean ± population standard deviation across fixed seeds.

## Multiclass Classification

| Fixture | Model | accuracy | macro_precision | macro_recall | macro_f1 | weighted_f1 | fpr | roc_auc | average_precision |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| separated | random_forest | 0.9861 ± 0.0104 | 0.9881 ± 0.0091 | 0.9834 ± 0.0173 | 0.9854 ± 0.0114 | 0.9861 ± 0.0104 | 0.0093 ± 0.0131 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 |
| separated | xgboost | 0.9667 ± 0.0068 | 0.9673 ± 0.0154 | 0.9582 ± 0.0075 | 0.9619 ± 0.0054 | 0.9665 ± 0.0066 | 0.0231 ± 0.0236 | 0.9968 ± 0.0023 | 0.9931 ± 0.0054 |
| separated | feedforward | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 | 0.0000 ± 0.0000 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 |
| overlap | random_forest | 0.7111 ± 0.0453 | 0.7174 ± 0.0720 | 0.6021 ± 0.0866 | 0.6287 ± 0.0840 | 0.6932 ± 0.0576 | 0.1343 ± 0.0285 | 0.8275 ± 0.0278 | 0.7069 ± 0.0592 |
| overlap | xgboost | 0.6833 ± 0.0312 | 0.6720 ± 0.0570 | 0.5995 ± 0.0506 | 0.6203 ± 0.0490 | 0.6754 ± 0.0366 | 0.1991 ± 0.0173 | 0.7991 ± 0.0230 | 0.6742 ± 0.0110 |
| overlap | feedforward | 0.7472 ± 0.0387 | 0.7535 ± 0.0252 | 0.6769 ± 0.0765 | 0.6970 ± 0.0575 | 0.7401 ± 0.0434 | 0.1574 ± 0.0327 | 0.8546 ± 0.0404 | 0.7723 ± 0.0626 |
| imbalanced | random_forest | 0.8278 ± 0.0104 | 0.7896 ± 0.0530 | 0.4815 ± 0.0241 | 0.5231 ± 0.0255 | 0.7951 ± 0.0123 | 0.0347 ± 0.0130 | 0.8016 ± 0.0410 | 0.6080 ± 0.0259 |
| imbalanced | xgboost | 0.8139 ± 0.0079 | 0.6701 ± 0.0355 | 0.4769 ± 0.0478 | 0.5082 ± 0.0545 | 0.7814 ± 0.0194 | 0.0486 ± 0.0214 | 0.7511 ± 0.0680 | 0.5637 ± 0.0604 |
| imbalanced | feedforward | 0.8278 ± 0.0258 | 0.7003 ± 0.0803 | 0.6227 ± 0.0535 | 0.6472 ± 0.0450 | 0.8211 ± 0.0261 | 0.0903 ± 0.0273 | 0.8067 ± 0.0514 | 0.6552 ± 0.0762 |

## Binary Detection

| Fixture | Model | precision | recall | f1 | fpr | fnr | roc_auc | average_precision |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| separated | random_forest | 0.9867 ± 0.0189 | 0.9792 ± 0.0295 | 0.9824 ± 0.0133 | 0.0093 ± 0.0131 | 0.0208 ± 0.0295 | 1.0000 ± 0.0001 | 0.9999 ± 0.0002 |
| separated | xgboost | 0.9668 ± 0.0331 | 0.9514 ± 0.0260 | 0.9581 ± 0.0078 | 0.0231 ± 0.0236 | 0.0486 ± 0.0260 | 0.9961 ± 0.0027 | 0.9951 ± 0.0035 |
| separated | feedforward | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 | 0.0000 ± 0.0000 | 0.0000 ± 0.0000 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 |
| separated | isolation_forest | 0.9412 ± 0.0000 | 1.0000 ± 0.0000 | 0.9697 ± 0.0000 | 0.0417 ± 0.0000 | 0.0000 ± 0.0000 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 |
| overlap | random_forest | 0.6983 ± 0.0606 | 0.4792 ± 0.1284 | 0.5617 ± 0.1018 | 0.1343 ± 0.0285 | 0.5208 ± 0.1284 | 0.7346 ± 0.0375 | 0.6825 ± 0.0631 |
| overlap | xgboost | 0.6262 ± 0.0405 | 0.5069 ± 0.0786 | 0.5587 ± 0.0639 | 0.1991 ± 0.0173 | 0.4931 ± 0.0786 | 0.7081 ± 0.0184 | 0.6738 ± 0.0174 |
| overlap | feedforward | 0.7189 ± 0.0372 | 0.6042 ± 0.1191 | 0.6509 ± 0.0737 | 0.1574 ± 0.0327 | 0.3958 ± 0.1191 | 0.7771 ± 0.0600 | 0.7680 ± 0.0680 |
| overlap | isolation_forest | 0.7845 ± 0.0541 | 0.2500 ± 0.0900 | 0.3736 ± 0.1073 | 0.0417 ± 0.0000 | 0.7500 ± 0.0900 | 0.7440 ± 0.0386 | 0.6983 ± 0.0594 |
| imbalanced | random_forest | 0.6750 ± 0.0650 | 0.2778 ± 0.0520 | 0.3895 ± 0.0549 | 0.0347 ± 0.0130 | 0.7222 ± 0.0520 | 0.7403 ± 0.0455 | 0.4581 ± 0.0568 |
| imbalanced | xgboost | 0.5829 ± 0.0356 | 0.2639 ± 0.0982 | 0.3499 ± 0.1015 | 0.0486 ± 0.0214 | 0.7361 ± 0.0982 | 0.7106 ± 0.0706 | 0.4439 ± 0.0831 |
| imbalanced | feedforward | 0.5861 ± 0.0805 | 0.5000 ± 0.1179 | 0.5324 ± 0.0810 | 0.0903 ± 0.0273 | 0.5000 ± 0.1179 | 0.7552 ± 0.0673 | 0.5502 ± 0.0984 |
| imbalanced | isolation_forest | 0.5613 ± 0.1643 | 0.2639 ± 0.1375 | 0.3532 ± 0.1638 | 0.0417 ± 0.0000 | 0.7361 ± 0.1375 | 0.7585 ± 0.0755 | 0.5199 ± 0.1340 |

## CPU batch benchmark

Predict-only milliseconds across 513 synthetic probe rows (256+256+1).

| Fixture | Seed | Model | Min | Median | Max | Max score delta |
|---|---:|---|---:|---:|---:|---:|
| separated | 42 | random_forest | 8.937 | 9.480 | 16.328 | 0 |
| separated | 42 | xgboost | 4.538 | 5.882 | 7.351 | 0 |
| separated | 42 | feedforward | 2.787 | 3.383 | 3.529 | 2.04e-10 |
| separated | 73 | random_forest | 11.099 | 12.492 | 14.803 | 0 |
| separated | 73 | xgboost | 4.677 | 5.432 | 7.679 | 0 |
| separated | 73 | feedforward | 2.748 | 3.131 | 4.698 | 2.33e-09 |
| separated | 109 | random_forest | 10.236 | 13.357 | 14.327 | 0 |
| separated | 109 | xgboost | 4.570 | 5.322 | 8.043 | 0 |
| separated | 109 | feedforward | 2.472 | 3.027 | 4.102 | 0 |
| overlap | 42 | random_forest | 11.294 | 12.000 | 15.314 | 0 |
| overlap | 42 | xgboost | 5.082 | 5.382 | 5.961 | 0 |
| overlap | 42 | feedforward | 2.581 | 3.502 | 4.450 | 2.98e-08 |
| overlap | 73 | random_forest | 10.502 | 11.435 | 14.715 | 0 |
| overlap | 73 | xgboost | 5.184 | 5.708 | 7.589 | 0 |
| overlap | 73 | feedforward | 2.800 | 3.026 | 3.753 | 5.96e-08 |
| overlap | 109 | random_forest | 13.548 | 14.424 | 16.255 | 0 |
| overlap | 109 | xgboost | 5.211 | 7.739 | 8.514 | 0 |
| overlap | 109 | feedforward | 2.427 | 2.468 | 2.577 | 2.98e-08 |
| imbalanced | 42 | random_forest | 17.891 | 18.809 | 22.779 | 0 |
| imbalanced | 42 | xgboost | 6.177 | 9.970 | 16.208 | 0 |
| imbalanced | 42 | feedforward | 3.115 | 4.073 | 5.639 | 0 |
| imbalanced | 73 | random_forest | 10.271 | 10.784 | 13.902 | 0 |
| imbalanced | 73 | xgboost | 5.379 | 6.733 | 8.266 | 0 |
| imbalanced | 73 | feedforward | 2.603 | 3.203 | 5.846 | 8.94e-08 |
| imbalanced | 109 | random_forest | 12.262 | 15.697 | 15.737 | 0 |
| imbalanced | 109 | xgboost | 7.982 | 8.430 | 8.983 | 0 |
| imbalanced | 109 | feedforward | 2.925 | 4.220 | 4.744 | 2.98e-08 |
