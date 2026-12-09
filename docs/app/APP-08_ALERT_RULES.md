# APP-08 Alert Rules

## Cấu hình

`src.alerts.rules.evaluate_alert(prediction, policy)` nhận `PredictionRecord` đã
validate và `AlertPolicy`. Nạp cấu hình qua `AlertPolicy.model_validate(mapping)`
hoặc `AlertPolicy.model_validate_json(text)`. Cấu hình thiếu trường, thừa trường,
có label trùng, rule tham chiếu label ngoài danh sách hoặc có threshold sai
phạm vi sẽ phát sinh `ValidationError`. Mọi policy phải khai báo đầy đủ các
trường dưới đây. Engine độc lập với HTTP và SQLite.

Ví dụ tổng hợp dành riêng cho test.

```python
from src.alerts.rules import AlertPolicy, evaluate_alert
from src.api.schemas import PredictionRecord

policy = AlertPolicy.model_validate({
    "model_name": "synthetic_model",
    "model_version": "fixture-v1",
    "confidence_calibrated": True,
    "known_labels": ["fixture_normal", "fixture_attack"],
    "label_rules": [
        {"label": "fixture_attack", "severity": "fixture_class", "min_confidence": 0.75},
    ],
    "anomaly_rule": {
        "severity": "fixture_anomaly",
        "direction": "at_or_below",
        "threshold": -2.5,
        "minimum_score": -5.0,
        "maximum_score": 0.0,
    },
})

prediction = PredictionRecord(
    model_name="synthetic_model",
    model_version="fixture-v1",
    predicted_label="fixture_attack",
    confidence=0.75,
)
decision = evaluate_alert(prediction, policy)
assert decision.alert
```

`confidence_calibrated=True` là xác nhận của bên nạp policy dựa trên metadata
AI đáng tin cậy cho đúng cặp `model_name` và `model_version`. Khi metadata chưa
xác nhận calibration, đặt `False`. Engine dùng cấu hình đã validate trong bộ
nhớ. Nguồn lưu, quy trình duyệt và cơ chế nạp policy production thuộc phần
tích hợp sau khi có quyết định của nhóm.

## Ngữ nghĩa quyết định

- Engine so khớp chính xác tên và phiên bản model, sau đó so khớp label phân
  biệt hoa thường. Model sai hoặc label ngoài `known_labels` chặn cả hai
  tín hiệu và trả `model_mismatch` hoặc `unknown_label` tương ứng.
- Label đã biết mà thiếu `LabelRule` trả `no_label_rule` cho nhánh phân loại.
  Có thể dùng `label_rules=[]` để tắt toàn bộ nhánh này. Một rule có
  `min_confidence=None` là lựa chọn tường minh chỉ xét label. Rule có threshold
  yêu cầu confidence hữu hạn trong `[0, 1]` theo schema hiện hành và xác nhận
  calibration. Confidence vắng hoặc null trả `confidence_missing`. Có giá trị
  nhưng thiếu xác nhận trả `calibration_unconfirmed`. So sánh dùng `>=`, nên
  đúng bằng ngưỡng vẫn đạt.
- `anomaly_rule=None` tắt nhánh anomaly. Khi bật, score null trả
  `anomaly_missing` và score ngoài miền trả `anomaly_out_of_range`. Hai cận
  của miền là bao hàm. `None` ở một cận biểu thị phía đó không giới hạn.
  Hướng `at_or_above` dùng `>=`, hướng `at_or_below` dùng `<=`. Score âm được
  chấp nhận theo miền khai báo. Nhánh anomaly chỉ đọc `anomaly_score`, kể cả
  khi confidence vắng mặt hoặc label đã biết không có rule phân loại.
- `AlertDecision` chứa quyết định `classification` và `anomaly` với `reason`,
  `alert` và `severity` riêng. `AlertDecision.alert` là OR của hai tín hiệu.
  Nếu cả hai cùng kích hoạt, kết quả giữ cả hai severity. Mỗi severity kích
  hoạt đến từ cấu hình. Tín hiệu bị chặn có `severity=None`. Engine giữ nguyên
  bản ghi đầu vào và không sinh event.

## Giới hạn và nội dung chờ S0

APP-08 cung cấp core engine và unit test tổng hợp. `POST /events` tiếp tục lưu
cờ `alert` do caller cung cấp theo APP-07. Event schema, SQLite và dashboard
metrics placeholder hiện hành giữ nguyên. Việc kết nối Predictor thuộc task
tích hợp. Lifecycle `acknowledged` và `resolved` cần quyết định riêng.

- DATA và AI xác nhận canonical label mapping theo model trước khi lập danh
  sách label và rule production.
- AI xác nhận nguồn metadata calibration, cách gắn với model/version và ý
  nghĩa của confidence tùy chọn. Với anomaly, xác nhận nguồn điểm, miền,
  hướng và phương pháp chọn threshold dựa trên validation.
- APP và nhóm duyệt threshold, severity, các label được phép dùng rule chỉ
  xét label và cách xử lý khi thiếu tín hiệu hoặc gặp unknown label. Đồng thời
  xác nhận việc OR hai tín hiệu, xử lý khi cả hai kích hoạt và cách biểu diễn
  kết quả trong event ở giai đoạn tích hợp. Các giá trị fixture chỉ phục vụ
  kiểm thử engine.
