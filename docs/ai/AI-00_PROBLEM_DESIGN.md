# AI-00 Thiết kế bài toán và quy trình đánh giá AI

**WIFI-AI SECURE · Wave 0.1 · Quốc Đạt · 04/12/2026**

Tài liệu đề xuất thiết kế ba bộ phân loại đa lớp Random Forest, XGBoost, FeedForward và một nhánh Isolation Forest độc lập. Đây là thiết kế trước khi triển khai, chưa có kết quả thực nghiệm AWID3. Trạng thái: **chờ review AI-00 và xác nhận nhóm**, chưa DONE, chưa công nhận G0/S0. Chỉ bắt đầu AI-01 sau nghiệm thu task hiện tại.

## 1. Cơ sở thiết kế và hiện trạng

### 1.1 Tài liệu đã đối chiếu

- Toàn bộ `Wifi_AI_Secure_Project_Plan.docx` phiên bản 1.0 ngày 23/11/2026 ở workspace: mục 1–14, bảng biểu, kiến trúc, RACI, AC-01–AC-08, phụ lục A/B và header/footer. SHA-256: `a8bbc79c8775779e470cb69bbd9d020ba8e0565dee75662f54e032c15cda43a4`. Đây là cơ sở kỹ thuật và phạm vi đồ án; không đưa file gốc vào commit.
- [README](../../README.md), [WORK_PLAN](../WORK_PLAN.md), [INTERFACE_CONTRACT](../INTERFACE_CONTRACT.md), [PARALLEL_WORK_MATRIX](../PARALLEL_WORK_MATRIX.md) trên `develop` tại `f9e3a475f040a3d86917eacfb96c356310d5234f`. Master plan xác định task, dependency, ownership và gate; contract hiện hành xác định ranh giới tích hợp.
- [Issue #2](https://github.com/hphuc032/Wifi-AI-Secure/issues/2), lịch sử các branch, PR [#4 DATA](https://github.com/hphuc032/Wifi-AI-Secure/pull/4) và [#5 APP](https://github.com/hphuc032/Wifi-AI-Secure/pull/5), kiểm tra ngày 04/12/2026.
- Toàn bộ `docs/data/` và README module DATA tại `82fd45c006c5ff7350a62588196d202068c3eee0`; `docs/app/APP-00_SETUP.md`, README module APP và dependencies tại `65930ff27cf0cbd2e0dda526a80027f4a7afd2e2`. Đây là nội dung ở branch đang review, chưa nghiệm thu trên develop.
- README scaffold AI tại `src/models/README.md`. Không tìm thấy `AGENTS.md` trong checkout và các thư mục cha được kiểm tra.
- Repository tham khảo được clone riêng, chỉ đọc tại commit `9860d86a127d7252cc2e36dea807867dda0d8a70`; phạm vi audit ở mục 11.

### 1.2 Tiến độ thực tế

| Hạng mục | Bằng chứng | Kết luận được phép |
| --- | --- | --- |
| main | `fb735f84f51037e7145ee28c7b562978bda818ec` | README khởi tạo, chưa release AI |
| develop | `f9e3a47` | Bốn tài liệu điều phối, chưa tích hợp data/training/app code |
| AI trước AI-00 | `7ac8a9af58fe342a542c44988c6b4ee671607f69` | Chỉ README scaffold; Issue #2 mở; chưa có model |
| DATA | PR #4 mở, chưa merge | Có inventory/profiling code và test tổng hợp theo owner; AWID3 thật còn BLOCKED, chưa có schema/split bàn giao |
| APP | PR #5 mở, chưa merge | Có FastAPI/Streamlit skeleton; owner báo 6 smoke tests; chưa tích hợp AI, SQLite/alert chưa triển khai |
| Gate | Chưa thấy xác nhận cả ba | Không suy diễn G0/S0/G1/G2 đã đạt từ branch/Issue/code |

Body PR #4 báo 20 test, handoff DATA mới hơn báo 23; đây là số liệu owner công bố, chưa chạy lại trong AI-00. Chữ DONE trong handoff DATA không thay thế yêu cầu PR merge và nghiệm thu của master plan.

Checkout chính được clone mới vào `Wifi-AI-Secure`, remote `https://github.com/hphuc032/Wifi-AI-Secure.git`, working tree sạch ban đầu. Chuyển đúng `feature/ai-models`. Fast-forward từ develop không khả thi vì phân kỳ; merge `origin/develop` giữ lịch sử bằng merge commit, không có conflict. Không rebase/force-push hoặc sửa DATA/APP. File mới chỉ ở `docs/ai/`; README scaffold AI từ commit cũ vẫn xuất hiện trong diff PR so với develop.

## 2. Mục tiêu phạm vi và bài toán

Phiên bản đầu hỗ trợ **offline CSV inference** trên AWID3 được cấp quyền. Một mẫu là một hàng CSV với ý nghĩa, nguồn capture và provenance do DATA xác minh; không mặc định tương đương một frame/flow/window trong môi trường live.

**Phân loại có giám sát:** với vector số x có N feature đúng thứ tự và nhãn y thuộc K lớp canonical đã xác minh, RF/XGBoost/FeedForward học hàm trả một nhãn thuộc tập lớp đó. Bao gồm lớp bình thường nếu DATA xác minh. Các mô hình dùng cùng split chính thức và mapping. Đây là closed-set classification, không chứng minh nhận biết mọi tấn công mới.

**Anomaly detection:** Isolation Forest học hành vi bình thường từ **Normal-only Train**, trả điểm bất thường và quyết định theo threshold từ Validation. Nhãn Normal phải lấy từ DATA mapping, không hardcode `NORMAL`, `Normal` hoặc ID 8. Anomaly không phải tên loại tấn công; có thể là hành vi hợp lệ khác phân phối.

Không voting bốn mô hình, không tự động chặn/phản công, không cam kết tỷ lệ phát hiện. PCAP/live là mở rộng sau G4, cần extractor tương thích và dữ liệu lab riêng. CNN/LSTM ngoài phạm vi hiện tại. Synthetic chỉ kiểm thử pipeline ở task sau, không làm kết quả AWID3.

## 3. Lựa chọn và giới hạn mô hình

| Mô hình | Vai trò và lý do chọn | Ưu điểm dự kiến | Giới hạn và kiểm soát |
| --- | --- | --- | --- |
| Random Forest | Baseline đầu tiên cho dữ liệu bảng để kiểm chứng pipeline | Phi tuyến, class weight, importance; thường không cần scaler | Model có thể lớn, lệch lớp và học dấu vết capture; giới hạn depth/leaves/trees, đo per-class metrics |
| XGBoost | So sánh boosting với baseline trên cùng dữ liệu | Regularization, sampling, early stopping | Nhạy API/version và tuning; khai báo budget, không fallback âm thầm bỏ early stopping |
| FeedForward PyTorch | So sánh học biểu diễn phi tuyến trên vector số | Minibatch, checkpoint, kiến trúc linh hoạt | Cần scaler Train-only, nhạy seed/imbalance; softmax chưa đảm bảo calibration |
| Isolation Forest | Nhánh bất thường độc lập taxonomy classifier | Không cần attack trong fit, có score liên tục | Nhạy feature/Normal distribution; không định danh attack; threshold chỉ chọn từ Validation |

Kiến trúc NN khởi đầu theo DOCX, chỉ là ứng viên: `N → Linear(512) → BatchNorm → ReLU → Dropout(0.30) → Linear(256) → BatchNorm → ReLU → Dropout(0.30) → Linear(128) → ReLU → Dropout(0.20) → Linear(K)`. Dùng logits với CrossEntropyLoss, Adam, learning rate khởi đầu 0.001, batch size khởi đầu 256. Chọn checkpoint bằng Validation Macro F1, tie-break Validation loss; khai báo patience/min_delta và epoch budget trước chạy. BatchNorm không cập nhật state khi validation/inference. Xử lý batch training cuối có một mẫu bằng policy có log; không bỏ mẫu Validation/Test.

RF xem xét n_estimators/max_depth/min_samples_leaf/class_weight; XGB dùng objective đa lớp với N/K từ schema, xem xét depth/learning rate/rounds/regularization/sampling. Không tuyên bố NN hoặc boosting tốt hơn RF. AI-00 không cài dependency, pin library hoặc triển khai mô hình.

## 4. Tiếp nhận DATA và hợp đồng input

### 4.1 Bàn giao G1 và G2

DATA sở hữu schema, mapping, split và preprocessor. AI xác thực và báo lỗi; không tự tạo split chính thức hoặc sửa mapping.

| Thành phần | AI kiểm tra | Khi chưa đạt |
| --- | --- | --- |
| Source/version/inventory | Phiên bản gói, file IDs, SHA-256, điều khoản, nguồn capture | Dừng thực nghiệm thật; fixture ghi rõ synthetic |
| Feature schema | Ordered raw/output names, dtype, đơn vị, missing/unknown policy, excluded columns, version/hash | Không lấy 29 cột đầu hoặc tự dùng mọi cột trừ Label |
| Label mapping | Raw → canonical → ID, class order, Normal canonical, unknown policy | Không fit LabelEncoder mới, không đổi unknown thành Normal hoặc drop âm thầm |
| Split manifest | Train/Validation/Test row IDs/khóa truy nguyên, file/group/time, seed, strategy, hashes, class support, leakage audit | Chờ DATA; không chia lại để tăng score |
| Preprocessor | Artifact đã fit, input/output order, version, dtype, fit provenance và state | Không fit lại lúc validation/inference, không normalize hai lần |
| X và y | Mỗi X có shape (n_split,N), len(y)=n, số hữu hạn, ID hợp lệ, không có label/source ID làm feature | Fail trước fit; nhóm review lớp không có trong Train |

**N** lấy từ ordered output schema sau transform, **K** từ mapping đã duyệt sau G1. Số raw columns có thể khác chiều sau one-hot. Chưa có N/K chính thức; không mặc định 29/14. Feature names phải khớp cả tên và thứ tự ở ba ma trận.

Contract đề xuất `build_dataset(config)` trả `(X_train, X_valid, X_test, y_train, y_valid, y_test, metadata)`. Feature names được yêu cầu trong đầu ra nhưng không có vị trí riêng trong tuple ví dụ. Đề xuất `metadata.feature_names` chứa ordered list, cần DATA/AI xác nhận S0; không tự thêm phần tử tuple hoặc sửa shared file. Tuning wrapper chỉ nhận Train/Validation; Test giữ tách khỏi search đến AI-13.

### 4.2 Predictor input dự kiến

`Predictor.predict(features)` nhận **ma trận số đã transform đúng một lần**, với tên và thứ tự cột khớp output schema đã lưu. CSV raw qua DATA validator/transform trước khi gọi Predictor; APP điều phối. Array không tên chỉ được adapter nội bộ chấp nhận sau kiểm tra schema hash/N/dtype/order; shape đúng chưa đủ.

Từ chối cột thiếu/thừa/trùng, tráo thứ tự, sai dtype, NaN/Inf ngoài policy và version không khớp. Không reorder/fill âm thầm. Missing xử lý bằng preprocessor Train đã duyệt, không bằng model wrapper. Không yêu cầu Label cho inference mới; Label chỉ cần cho supervised training/evaluation. Input rỗng trả list rỗng; lỗi trả thông báo rõ, không tạo prediction giả. Bảo toàn số và thứ tự hàng kể cả chia batch.

## 5. Train Validation Test và tái lập

1. DATA xác minh nguồn, giữ capture/session/time metadata phục vụ split, audit duplicate/near-duplicate và identifier leakage. Không đưa nhãn/capture ID hoặc trường tiết lộ kịch bản vào X khi chưa review.
2. DATA quyết định split chính thức, tỷ lệ và seed sau kiểm tra độ phủ lớp. Ưu tiên group/time khi metadata đáng tin; thiếu metadata cần công bố giới hạn và nhóm duyệt fallback. AI không mặc định random row split hoặc tỷ lệ 70/15/15.
3. Sau split, chỉ fit imputer/encoder/scaler/selector trên Train. Resampling/class weights chỉ từ Train. Không SMOTE/undersample Validation/Test. CV nội bộ Train phải fit transformer riêng trong training fold, không dùng fold validation để fit.
4. Validation/Test chỉ transform bằng artifact đã fit. RF/XGB và NN có thể dùng representation khác nếu DATA duyệt, version hóa riêng và báo khác biệt, nhưng cùng split/mapping; ưu tiên cùng feature set để so sánh công bằng.
5. Fit classifier trên Train, dùng Validation cho tuning/early stopping/model selection. Khai báo search space, trial budget, seed list và tài nguyên trước chạy. Calibration nếu cần dùng phần riêng trong Train hoặc Validation do DATA xác nhận, tách khỏi phần đánh giá lựa chọn; không dùng Test.
6. Freeze model, preprocessing, schema, mapping, threshold và protocol trước AI-13. Không tự refit Train+Validation vì làm đổi artifact/threshold; protocol refit nếu có phải duyệt trước khi mở Test.
7. AI-06–12 chỉ báo Train/Validation hoặc fixture có nhãn nguồn. AI-10 so sánh bằng Validation. AI-13 đánh giá cuối trên Test untouched có Normal/Attack; không dùng score Test chọn winner, feature hoặc threshold. Phân tích Test sau đó chỉ đề xuất nghiên cứu mới, cần holdout mới để đánh giá lại.

Mỗi run lưu experiment ID, ISO-8601 timezone, Git SHA/dirty flag, dataset/schema/mapping/preprocessor/split hashes, exact config, Python/NumPy/sklearn/XGB/PyTorch/DataLoader worker seeds, Python/libs/OS/CPU/GPU/RAM/thread settings và deterministic flags. Ghi class counts trước/sau resampling, số mẫu fit, group/split provenance và giới hạn nondeterminism. Không hứa bitwise reproducibility trên mọi GPU/version; reload kiểm tra label equality và tolerance số đăng ký trước.

**Isolation Forest:** estimator chỉ fit Normal Train. Đề xuất DATA fit một preprocessor riêng **Normal-only Train** nếu có bước học thống kê, giữ semantics/order đã duyệt và version riêng. Nếu chỉ có preprocessor supervised fit toàn Train, phải ghi rõ và review phương án, không gọi toàn nhánh là Normal-only. Validation/Test chỉ transform state đã fit.

## 6. Evaluation protocol

### 6.1 Classifier đa lớp

Dùng canonical class order từ mapping. Confusion Matrix hàng = nhãn thật, cột = dự đoán; báo counts và row-normalized matrix, support và denominator. Với lớp c:

- Precision_c = TP_c/(TP_c+FP_c); Recall_c = TP_c/(TP_c+FN_c).
- F1_c = 2TP_c/(2TP_c+FP_c+FN_c); **Macro F1** = trung bình F1_c trên K lớp đã chốt, là chỉ số chính.
- Accuracy = số đúng/n chỉ bổ trợ; weighted F1 nếu báo phải ghi rõ average.
- Denominator 0 cần flag undefined và support. Tính macro cố định dùng zero_division=0 kèm flags, không loại lớp âm thầm để tăng macro; không có mẫu đánh giá không chứng minh phát hiện tốt.

FPR vận hành quy dẫn positive = mọi attack đã xác minh, negative = Normal. FP = true Normal predicted non-Normal; TN = true Normal predicted Normal; **FPR = FP/(FP+TN)**. Báo counts, tỷ lệ và Normal support; không có Normal thì N/A kèm lý do. Không nhầm với 1−Precision. FPR one-vs-rest từng lớp nếu có phải tên riêng.

PR-AUC/ROC-AUC đa lớp chỉ tính khi có score/probability đúng class order và mỗi one-vs-rest có cả positive/negative. Báo per-class curves, eligible classes và cách macro averaging; thiếu support ghi N/A. Không tạo AUC từ hard labels, không dùng AUC che Recall thấp của lớp hiếm.

### 6.2 Anomaly score và threshold

Định nghĩa riêng cho sklearn IF: **s(x) = -score_samples(x)**, càng lớn càng bất thường. Raw score không cam kết chuẩn hóa [0,1], không là xác suất. Không trộn với decision_function có offset hoặc predict mặc định; metadata lưu score method/đổi dấu/version. Xem [IsolationForest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html).

Đề xuất `is_anomaly = s(x) > tau`. Nhóm chốt target FPR **alpha** và Normal Validation minimum support trước AI-09; AI-00 không tự đặt mức nghiệm thu. Với mỗi IF fit Normal Train, chọn tau nhỏ nhất trong các score Normal Validation quan sát được sao cho empirical FPR ≤ alpha. Comparator nghiêm ngặt `>` xử lý ties rõ; lưu order statistic/quantile method, tie rule, n và số FP. Nếu thiếu Normal Validation hoặc ngưỡng không có giá trị sử dụng, ghi hạn chế và dừng bàn giao threshold chính thức. Alpha=0 trên mẫu hữu hạn không bảo đảm FPR thật bằng 0; báo counts và uncertainty/khoảng tin cậy.

Chọn hyperparameters IF theo protocol Validation: đáp ứng FPR constraint trên Normal Validation trước, cân nhắc Attack Recall nếu Validation có nhãn attack, tie-break latency/size. Công bố việc dùng attack để đánh giá/chọn tham số; không đưa attack vào fit. Validation chỉ có Normal thì không tối ưu attack recall hoặc tính PR/ROC nhị phân; chỉ đánh giá ổn định/FPR và ghi giới hạn.

Đánh giá anomaly có positive = Attack/Anomaly, negative = Normal: Precision, Recall, F1, FPR, Confusion Matrix 2×2, PR-AUC và ROC-AUC nếu đủ hai nhóm. Ground-truth attack chỉ để đánh giá, không phải tên IF suy ra. Báo per-attack recall khi mapping cho phép.

Quy ước PR-AUC chính là **Average Precision (AP)** không nội suy theo average_precision_score; lưu `pr_auc_method=average_precision`. Trapezoidal PR area nếu có phải tên khác và ghi phương pháp. Xem [định nghĩa AP](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html). Ranking AUC không cần calibration nhưng cần đúng score direction.

### 6.3 Latency và model size

Đo cùng máy/runtime/CPU/GPU/RAM/thread count, khai báo batch size, số hàng, dtype, warmup và số lần lặp. Dùng monotonic timer, GPU synchronize khi cần; tách cold load, preprocessing, predictor-only và end-to-end. Báo median/p95 theo batch, ms/row quy đổi có nhãn và throughput rows/s; không gọi p95 batch là p95 request riêng. Benchmark Validation đại diện để chọn model; không chọn bằng Test latency.

Model size báo bytes/MiB model artifact riêng và tổng bundle gồm preprocessor/metadata, ghi compression. File size không bằng RAM usage. Latency/size budgets chờ nhóm/APP xác nhận; AI-00 chưa có số đo.

## 7. Lựa chọn mô hình

Chọn classifier bằng Validation Macro F1 trong ứng viên đạt ràng buộc nhóm chốt trước (FPR, Recall lớp trọng yếu, latency, size). Khi chênh lệch trong tolerance đăng ký trước, ưu tiên Recall lớp hiếm/trọng yếu rồi latency, size và tính đơn giản. Lưu rationale, không đặt tolerance sau xem Test. Dùng cùng seed list, báo mean/std; không chọn seed tốt nhất đại diện, ghi run cụ thể của artifact triển khai.

Classifier mặc định argmax và tie-break theo class order. Confidence threshold cho alert thuộc APP policy, chọn bằng Validation theo mục đích được duyệt và version hóa riêng. Không dùng threshold IF cho classifier hoặc ngược lại. Không chọn winner bằng Test ở AI-10; Test cuối chỉ xác nhận/báo cáo AI-13.

## 8. Predictor version và bàn giao APP

### 8.1 Output tương thích contract

Giữ `Predictor.predict(features)` trả một record mỗi hàng có `predicted_label`, `model_name`, `model_version`. Label là canonical DATA mapping, không tự đổi hoa/thường hoặc tạo nhãn unknown. Kết quả IF không ghi đè predicted_label của classifier.

Contract cho confidence optional khi không có calibrated probability. Đề xuất mặc định **bỏ confidence** khi chưa hiệu chuẩn hoặc chưa có semantics được duyệt; không gán 0/1/ngẫu nhiên hoặc dùng 0.91 từ ví dụ contract. RF/XGB predict_proba và NN softmax không tự trở thành xác suất calibrated. Raw score nếu APP cần phải đề xuất field riêng qua review S0, chưa thêm vào shared contract. Calibration cần dữ liệu ngoài bước fit base model, ghi phương pháp, split fit/evaluate và reliability/Brier/log loss khi phù hợp. Xem [probability calibration](https://scikit-learn.org/stable/modules/calibration.html).

Contract đã cho phép `anomaly_score` riêng. Triển khai tương lai có thể đính kèm theo đúng row order và lưu IF version riêng trong bundle metadata. `is_anomaly`, threshold và IF version trong event details hoặc API riêng là **đề xuất chờ S0**, không là field bắt buộc mới. Ghép nhánh theo row index giữ nguyên, không ghép theo nhãn hoặc score đã sort.

APP tạo event_id/timestamp/source, quyết định alert/severity, lưu SQLite và hiển thị. AI không tạo capture timestamp giả hoặc biến anomaly thành kết luận attack. Lỗi model/artifact/schema báo rõ, không lưu như dự đoán thành công.

### 8.2 Bundle và metadata dự kiến

Model version là định danh immutable của weights + schema + mapping + preprocessing tương thích. Model name riêng: random_forest/xgboost/feedforward/isolation_forest; version classifier và IF riêng, bundle version liên kết. Thay weights/preprocessing/schema/mapping cần version mới; threshold/alert policy có version/hash, đóng băng cùng đánh giá. Quy tắc version chi tiết cần review G0/S0.

| Nhóm metadata | Nội dung dự kiến |
| --- | --- |
| Identity | experiment_id, bundle/model_name/model_version, owner, created_at, code SHA/dirty flag |
| Lineage | dataset/source version, inventory/split hashes, row counts, group/time strategy, seed |
| Input/labels | Ordered raw/output features, dtype, N/K, schema version/hash, mapping/hash, Normal canonical, probability class order |
| Preprocessing | Artifact location/hash/version, fitted_on, config/state provenance, output order, missing/unknown policy, transformed status |
| Training | Hyperparameters/seeds, resampling/class weights, search budget, selected checkpoint và Validation rationale |
| Anomaly | Normal-only provenance, score method/direction, tau/alpha, comparator/ties, Normal Validation n/FP, threshold version |
| Confidence | omitted/raw/calibrated semantics, method và fit/evaluation split nếu được duyệt |
| Evaluation | fixture/Validation/Test scope, report/metrics hashes, support/undefined policy, latency environment và sizes |
| Runtime | Python/libs/OS/hardware/threads, deterministic limits, serialized formats/hashes |

Bundle tương lai gồm model, fitted preprocessor, schema, mapping, metadata và hướng dẫn load/transform/predict. DOCX đề xuất artifacts/results nhưng master plan chưa cấp ownership các path đó cho AI. AI-00 chỉ thiết kế; storage/path/ignore phải thống nhất với APP/nhóm trước AI-11, không tạo shared directories hoặc commit binary. Chỉ load artifacts có nguồn/checksum đã duyệt; không nạp pickle/YAML object repo mẫu.

**Điểm mở G3:** hàng AI-10 nhắc readiness nhưng định nghĩa G3 cần Predictor API trong khi AI-11 mới packaging. Đề xuất AI-10 chuẩn bị model/data evidence, AI-11 hoàn thiện bundle/API độc lập; APP-10 chỉ tích hợp thật khi đủ G2/G3. Nhóm phải xác nhận cách ghi nhận gate, không tự đánh dấu đạt từ comparison.

## 9. Explainability và phân tích FP FN

RF/XGB impurity/gain importance chỉ là tín hiệu khám phá có bias; dùng permutation importance trên Validation cố định với seed/repeats và Macro F1 để đối chiếu. SHAP chỉ khi phù hợp model/library/tài nguyên, background từ Train. NN có thể dùng permutation importance thay vì mặc định SHAP. Giữ tên sau transform và mapping về cột gốc từ DATA; feature tương quan có thể chia sẻ/làm lệch importance. Không diễn giải tương quan thành nhân quả.

Trước freeze, phân tích Validation FP (Normal→attack/anomaly), FN (attack→Normal/không vượt tau) và attack→attack nhầm taxonomy. Tổng hợp theo lớp/capture/session/missing pattern/score bins, lấy mẫu có seed, lưu ID truy nguyên và hạn chế dữ liệu nhạy cảm. Phân biệt lỗi schema/data, domain shift và giới hạn mô hình. Sau AI-13 phân tích lỗi Test để công bố giới hạn, không tuning lại trên cùng Test. Explainability không chứng minh dự đoán đúng hoặc thiết bị đang tấn công.

## 10. Roadmap AI-00 đến AI-13

Giữ thứ tự master plan tại SHA mục 1. Mỗi task sau chờ nghiệm thu task hiện tại và dependency; bảng không là danh sách DONE.

| Task | Wave | Bàn giao | Dependency và bằng chứng dự kiến |
| --- | --- | --- | --- |
| AI-00 | 0.1 | Bài toán classifier/anomaly/metrics, tài liệu này | Review DOCX/contract/master plan, xác nhận G0 và điểm mở S0 |
| AI-01 | 0.2 | Train/evaluate skeleton synthetic | AI-00 nghiệm thu, Python/ownership/dependency/cách chạy thống nhất; không giả định AWID3 |
| AI-02 | 0.3 | Fixture đúng contract và baseline pipeline thử | AI-01 nghiệm thu, review prediction/event/input, chuẩn bị S0; không báo performance thật |
| AI-03 | 1.1 | RF baseline fixture | AI-02 và S0 xác nhận; test module độc lập |
| AI-04 | 1.2 | Metric pipeline, confusion matrix, per-class fixture | AI-03; metric/order policy đã review, chưa có AWID3 performance |
| AI-05 | 1.3 | RF với schema xác minh, kiểm tra input | AI-04 + DATA-05; G1 về feature/dtype/label/order |
| AI-06 | 1.4 | RF baseline split chính thức, config/seed | AI-05 + DATA-06; split/preprocessor/leakage đủ điều kiện G2; selection Train/Validation |
| AI-07 | 2.1 | XGBoost tuning Train/Validation | AI-06 nghiệm thu, S1/G2 xác nhận, cùng split/order/mapping |
| AI-08 | 2.2 | FeedForward checkpoint/early stopping | AI-07 nghiệm thu theo yêu cầu làm từng task; preprocessing bàn giao |
| AI-09 | 2.3 | IF Normal-only Train, tau Validation | AI-08; Normal provenance, alpha/threshold protocol duyệt |
| AI-10 | 2.4 | So sánh RF/XGB/NN, per-class/Macro F1/FPR | AI-09; Validation comparison, chuẩn bị G3, chưa mở Test cuối |
| AI-11 | 3.1 | Predictor thống nhất/version/output | AI-10 + G2; đủ API/artifact/report cho G3 trước APP-10, xử lý điểm mở mục 8 |
| AI-12 | 3.2 | Prediction consistency/confidence/anomaly/latency | AI-11 + G3 xác nhận, cùng bundle cho module/E2E |
| AI-13 | 3.3 | Test untouched cuối, FP/FN/limitations | AI-12; freeze trước Test, phối hợp G4/S3 demo offline |

G0 là project/contract readiness, S0 review schema/interfaces sau Wave 0.3, không đồng nhất hai mốc. G1 schema thật, G2 dataset/split/preprocessing, S1 xác nhận bàn giao, G3 bundle/API/report, G4/S3 E2E; G5 release toàn hệ thống ngoài AI-00. Không có S2 được định nghĩa rõ nên không tự tạo gate. Master plan cho phép một số task độc lập song song nhưng yêu cầu hiện tại là chỉ thực hiện AI-00, không tự mở task khác.

## 11. Audit repository tham khảo

Tất cả nguồn cố định tại [commit 9860d86](https://github.com/shahal-dev/wifi-ids/tree/9860d86a127d7252cc2e36dea807867dda0d8a70). Chỉ đọc code/config/report; không sửa/push, chạy training/evaluate hoặc nạp model binary.

| File | Điều học hỏi | Rủi ro hoặc khác biệt |
| --- | --- | --- |
| configs/config.yaml | Tách model/data/training/seed, architecture switch | Hardcode 29/14, đường dẫn máy tác giả, GPU/workers; không dùng nguyên cấu hình |
| src/models/classifier.py | fit/predict/proba wrapper, configurable NN, save/load/importance | RF có hardcode; XGB fallback có thể bỏ early stopping; evaluate trả weighted F1; pickle model chưa đủ bundle schema/preprocessing |
| src/training/trainer.py | Validation checkpoint/early stopping và logging | Nhạy tên monitor/config/GPU; phải kiểm tra checkpoint chọn/nạp, không mặc định final epoch là best |
| src/data/dataset.py | Feature list và transformer truyền vào, array loader | Tự fit median imputer trên dataset đang load dù nhận scaler ngoài; scaler/encoder có thể tự fit khi thiếu; không dùng như vậy cho Validation/Test |
| scripts/train.py | Orchestration, config/seed/report theo run | load_and_prepare_data fit imputer/scaler trước split_data; random row split thiếu group audit; mapping hardcode, unknown đổi Normal, nhánh continue với nhãn tên có thể giảm y_names gây lệch X/y |
| scripts/evaluate.py | Tách metrics/report/plots | main còn placeholder test loader; checkpoint cần kiến trúc/data lineage; CLI chưa chứng minh đánh giá tái lập hoàn chỉnh |
| preprocess_script/awid3_preprocessor.py | Header audit và phân nhóm feature | Fixed UNIVERSAL_COLUMNS/KNOWN_LABELS; categorical encoder và median/mode theo file trước split; cột thiếu có thể bỏ, unknown label bị loại; concat chunks vẫn giữ toàn file RAM; frame.number/time có thể tiết lộ capture |
| MODEL_SWITCHING.md và README | Chuyển model qua config | CNN/LSTM ngoài phạm vi; README/CLI và số feature không đồng nhất; bảng score/tốc độ không là kết quả nhóm |

Đã kiểm tra classification_report/evaluation_metrics của RF `models/random_forest/20250617_142943/`, XGB `models/xgboost/20250617_143805/`, config, hparams dưới logs và training_output.log. Config/hparams chứa Python object tags/binary payload: đọc text, không deserialize. Tracked files không cho thấy scaler/encoder/schema/split manifest riêng đủ để tái lập bundle; save model không chứng minh đủ các thành phần đó.

**Số liệu tác giả, không phải kết quả nhóm:** RF JSON ghi Accuracy khoảng 0.99515 nhưng Macro F1 khoảng 0.72294, Recall RogueAP/SQL_Injection/SSH bằng 0. RF report có 150.000 mẫu, XGB có 5.509.944 mẫu nên không so trực tiếp hiệu năng/tốc độ như cùng test set. MODEL_SWITCHING có bảng khác run JSON; log có lỗi EarlyStopping chờ val_f1_score trong khi module log val_f1. Đây là lý do yêu cầu per-class support/manifest/config/monitor validation, không là kết luận mọi run tác giả đều lỗi. Nhóm chưa tái lập các metrics đó, không lấy chúng làm target nghiệm thu.

Không sao chép code hoặc kết quả repo mẫu. Các pattern config/wrapper/checkpoint chỉ dùng để thiết kế implementation riêng; evidence thực nghiệm phải do nhóm tự tạo theo protocol này.

## 12. Mâu thuẫn dependencies và câu hỏi nhóm

| Điểm mở | Bằng chứng và cách xử lý AI-00 | Người và mốc cần chốt |
| --- | --- | --- |
| IF optional hay bắt buộc | WORK_PLAN/Issue #2 optional; DOCX/master plan có AI-09; thiết kế IF đầy đủ theo yêu cầu hiện tại, không sửa nguồn chung | Cả ba G0/S0 xác nhận phạm vi |
| Branch/package | DOCX ví dụ feature/ml-models, src/wifi_ai_secure; master plan/Issue feature/ai-models và src/models/training/evaluation | Dùng ownership/branch hiện hành, không chuyển source; G0 |
| Python/dependency | DOCX 3.11, APP 3.11.9, DATA test 3.14.2; README requirements.txt chưa có develop, APP có requirements-app.txt | Đề xuất runtime 3.11, pin sau compatibility review trước G0; chưa chứng minh AI stack máy thứ hai |
| Confidence | DOCX score/probability; contract optional khi chưa calibrated | Bỏ confidence chưa calibrated, raw field cần PR chung; S0 |
| Feature order/tuple | Contract cấm reorder âm thầm, tuple thiếu feature_names riêng | Fail order sai; đề xuất metadata.feature_names, DATA/AI S0, xác minh G1 |
| Normal/N/K | NORMAL/Normal/ID 8 khác giữa nguồn | Chỉ DATA mapping sau G1 quyết định, không tự gộp/đổi nhãn |
| IF transformer/threshold | Chưa có Normal-only preprocessor, alpha/min support | DATA/AI duyệt provenance/score, APP xác nhận FPR budget trước AI-09 |
| Test/model selection | WORK_PLAN tuning muộn; master plan comparison AI-10 và final Test AI-13 | Validation-only AI-10, freeze trước AI-13; nhóm S0/S1 |
| G3/AI-11 | Gate đòi Predictor trước packaging | Chuẩn bị evidence rồi xác nhận đủ bundle/API, không tích hợp sớm; cả ba trước Wave 3.1 |
| Artifact paths/ignore | DOCX artifacts/results, master plan chưa cấp AI ownership; APP ignore còn review | Nhóm/APP chốt storage/ignore trước AI-11; không ghi artifacts AI-00 |
| Tên master plan | Ownership table nhắc WAVE_DEPENDENCY_PLAN.md, tracked file là PARALLEL_WORK_MATRIX.md | Dẫn file tồn tại, owner điều phối cập nhật riêng |
| Performance targets | Chưa có FPR/Recall/latency/size/tolerance chung | Chốt trước tuning, không đặt sau xem Test hoặc hứa score |

Đây là đề xuất review, chưa là quyết định nhóm hoặc thay đổi contract. Không ngăn bàn giao thiết kế AI-00, nhưng ngăn công nhận gate hoặc làm task vượt dependency.

Rủi ro chính: thiếu dữ liệu thật, lớp hiếm/thiếu split, identifier/capture leakage, label/order drift, normalize trùng, Normal không đại diện, overfit Validation, model chậm/lớn, môi trường khác và domain shift. Kiểm soát bằng DATA handoff có hashes/support, contract fail-fast, Train-only fit, search budget/freeze, Normal-only provenance, benchmark cùng môi trường và đánh giá domain riêng. Nếu phát hiện leakage/split lỗi nghiêm trọng, trả về DATA/nhóm sửa protocol và version lại, không che bằng score cao.

## 13. Acceptance criteria và kiểm tra

| Mã AI-00 | Điều kiện | Bằng chứng | Trạng thái bàn giao |
| --- | --- | --- | --- |
| AC-AI00-01 | Đọc đầy đủ DOCX/develop/Issue/remote progress | Mục 1/12, SHA và nguồn | Đã đối chiếu, chờ review |
| AC-AI00-02 | Ba classifier và IF độc lập, vai trò/giới hạn | Mục 2/3/6/7 | Đã thiết kế, không performance claim |
| AC-AI00-03 | Input/output contract và ownership | Mục 4/8 | Đã thiết kế, điểm mở chờ S0 |
| AC-AI00-04 | DATA schema/mapping/order, không giả định N/K | Mục 4/5 | Đã quy định, schema thật chờ G1 |
| AC-AI00-05 | Train-only fit, threshold Validation, Test untouched | Mục 5/6/7 | Đã quy định, thực nghiệm task sau |
| AC-AI00-06 | Metrics/support/FPR/AUC/latency/size/selection | Mục 6/7 | Đã thiết kế, budget chờ nhóm |
| AC-AI00-07 | Predictor/version/metadata/explainability/FP/FN | Mục 8/9 | Đã thiết kế, chưa code |
| AC-AI00-08 | Audit mẫu/dependencies/risks/roadmap 00–13 | Mục 10/11/12 | Đã đối chiếu, không sao chép code/kết quả |
| AC-AI00-09 | Chỉ AI ownership, không training/data/dependency/shared changes | docs/ai và scaffold AI có trước | Kiểm tra Git trước commit/PR |
| AC-AI00-10 | Commit/push branch AI và Draft PR develop có evidence | PR và báo cáo bàn giao | Chỉ hoàn tất sau xác nhận remote; DONE vẫn chờ merge/nghiệm thu |

AC-01–08 của DOCX là tiêu chí **toàn dự án**, không đạt chỉ bằng tài liệu này: AC-01/02 chờ DATA/schema/pipeline; AC-03/04/05 chờ training/anomaly/evaluation; AC-06 chờ Predictor; AC-07 chờ Dashboard/E2E; AC-08 chờ hướng dẫn/báo cáo toàn hệ thống. AI-00 thiết kế để hỗ trợ các tiêu chí đó.

Kiểm tra thực tế AI-00 gồm diff/whitespace, ownership, link nội bộ, roadmap đủ 14 task, so khớp contract và tự review 13 nội dung thiết kế. Không có training code để chạy unit/integration tests, không chạy lại tests DATA/APP trên branch chưa tích hợp, không gọi test owner báo là test AI-00. Không cài thư viện, huấn luyện, tải AWID3 hoặc tạo metrics/model binaries. Kết quả đã chạy ghi trong PR/báo cáo; kế hoạch kiểm thử không tự là pass.

## 14. Điều kiện bắt đầu AI-01

AI-00 được reviewer nghiệm thu và PR merge theo DONE của master plan. Người dùng cho phép commit/push/Draft PR nhưng chưa cho merge hoặc tự chuyển task. Cả ba xác nhận Python, ownership, dependency policy, cách chạy và input/output đủ G0. Các điểm S0 có owner/lịch review; điểm ảnh hưởng skeleton phải chốt trước code phụ thuộc.

AI-01 chỉ dựng train/evaluate skeleton dùng synthetic fixture; chưa cần AWID3 thật nhưng không được bịa N/K thật. AI-00 chưa tạo fixture/skeleton/training code. G1/G2 vẫn bắt buộc trước schema/data/model thật ở Wave sau.
