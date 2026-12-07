# AI-04 Đánh giá classifier trên Validation synthetic

Branch chuẩn bị nối tiếp AI-03. Cài stack Python 3.11.9 theo [AI-03](AI-03_RANDOM_FOREST.md), rồi chạy `python -B -m unittest discover -s tests/models -v` từ root. Suite trên Python 3.11.9 đạt 25/25, gồm regression AI-01/02, Random Forest và ví dụ tính tay.

`classification_metrics` nhận truth, predictions, thứ tự canonical và metadata. Score tùy chọn phải là ma trận số hữu hạn, có thứ tự cột khai báo đúng. ROC-AUC và Average Precision tính one-vs-rest cho lớp có cả positive lẫn negative. Báo cáo ghi lớp đủ điều kiện và lý do bỏ qua lớp còn lại. Khi không có score hoặc không lớp nào đủ điều kiện, kết quả là null kèm lý do. Không suy ra confidence hiệu chuẩn từ scores.

Confusion matrix có hàng true và cột predicted theo class order. Hàng thiếu support được chuẩn hóa thành null. Chỉ số per-class có denominator 0 dùng 0 theo quy ước tính macro và ghi cờ undefined. Macro tính trên toàn bộ class order, weighted F1 tính theo support. FPR chỉ tính nếu chỉ định rõ normal_label và có mẫu Normal thật trong Validation.

`evaluate_validation` nhận model, Split, run metadata và score callable tùy chọn. Metadata gồm seed, cấu hình, model, schema, mapping, split, nguồn, Git SHA và dependency versions. Latency đo một lần gọi predict cho cả batch, gồm validation nội bộ adapter, không gồm score callable. Artifact size đọc số byte của file nếu được cung cấp. Báo cáo phải serialize được bằng `json.dumps(..., allow_nan=False)`. Hàm evaluate mock của AI-01 giữ các metrics placeholder.

## Tái lập thử nghiệm

Chạy từ root trong môi trường đã cài dependency. Hai API huấn luyện và đánh giá chỉ nhận Train/Validation phù hợp với từng bước.

```python
import json
import subprocess
import sys

sys.path.insert(0, "tests/models")
from fixtures.synthetic import build_dataset, training_inputs
from src.training.random_forest import train_random_forest
from src.evaluation.classification import evaluate_validation

dataset = build_dataset(n_features=5, train_counts=(60, 24, 12), valid_counts=(12, 8, 0))
config, train, valid = training_inputs(dataset)
sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
model, baseline = train_random_forest(config=config, train=train, validation=valid, git_sha=sha)
result = evaluate_validation(model=model, validation=valid, metadata=baseline["metadata"],
                             normal_label="synthetic_class_0", score_predictor=model.predict_proba,
                             score_class_order=config.class_order, score_kind="probability",
                             prediction_rule="argmax")
print(json.dumps(result, allow_nan=False))
```

Với seed 42 và config RF mặc định, Validation 20 hàng cho accuracy và weighted F1 bằng 1, macro Precision/Recall/F1 bằng 2/3, FPR 0 và ROC-AUC/AP 1 trên hai lớp đủ điều kiện. Lớp thứ ba có support 0. Latency một batch thay đổi theo máy và từng lượt chạy. Không có model artifact trong thử nghiệm.

Fixture tạo các khoảng feature phân tách theo lớp, nên điểm số chỉ kiểm tra luồng và quy ước metric. Trước khi dùng AWID3 cần schema, mapping Normal, split manifest, transformer và kiểm tra leakage đã được DATA bàn giao. Classifier mới có thể tái sử dụng hàm này với score columns được căn chỉnh. Isolation Forest cần pipeline anomaly riêng.

### Quy ước ở branch hardening

- `score_kind="probability"` yêu cầu mỗi giá trị trong [0, 1] và tổng mỗi hàng bằng 1 trong sai số tuyệt đối 1e-6. `score_kind="decision"` nhận điểm số hữu hạn theo từng lớp, gồm cả điểm âm. Caller cũ không khai báo loại score được ghi là `unspecified` và giữ hành vi tính AUC từ điểm xếp hạng.
- Mặc định `prediction_rule="provided"` cho phép threshold và policy bên ngoài. Khi khai báo `argmax`, dự đoán phải khớp cột có điểm cao nhất, lấy lớp xuất hiện trước theo class order nếu đồng điểm.
- Evaluator kiểm tra JSON và provenance trước khi gọi model. Với Random Forest, kiểm tra thêm schema, seed đã fit và config. SHA do runner cung cấp được kiểm tra định dạng, việc xác minh checkout thuộc runner. `latency_measurement="single_predict_batch_smoke"` mô tả đúng phép đo một batch.
