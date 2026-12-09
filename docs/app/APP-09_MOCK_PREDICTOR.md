# APP-09 Mock Predictor Adapter

## Mock contract

`MockPredictor.predict(features)` nhận một `MockFeatureBatch` và trả về `list[PredictionRecord]`. Mỗi hàng tạo một record mới tại cùng vị trí trong output, kể cả hàng lặp. Batch rỗng có metadata hợp lệ trả về `[]`. Model metadata cố định là `app_mock_predictor` và `1.0.0`.

## Feature schema synthetic

Schema `mock-features-v1` có hai cột theo thứ tự `fixture_left`, `fixture_right`. Tên cột, batch và từng hàng sử dụng list hoặc tuple Python. Mỗi giá trị là `int` hoặc `float` hữu hạn. Ví dụ:

```python
from src.api.predictor import MockFeatureBatch, MockPredictor

batch = MockFeatureBatch(
    schema_version="mock-features-v1",
    feature_names=("fixture_left", "fixture_right"),
    rows=((0, 2), (3, 1), (3, 1)),
)
records = MockPredictor().predict(batch)
```

Hàng có `fixture_left > fixture_right` trả về `MOCK_SIGNAL`. Các trường hợp còn lại, gồm hai giá trị bằng nhau, trả về `MOCK_BASELINE`. Cùng nội dung input luôn cho cùng kết quả, kể cả giữa các instance. Hai nhãn chỉ dùng cho fixture.

## Input và output validation

Adapter trả `ValueError` khi thiếu metadata, sai schema version, tên cột thiếu/thừa/trùng/sai thứ tự, container sai kiểu, số giá trị của hàng sai, hoặc giá trị là boolean, chuỗi, null, NaN hay ±Inf. Metadata được kiểm tra cả với batch rỗng. Lỗi dữ liệu ghi chỉ số hàng tính từ 0 và tên cột khi xác định được. Mỗi output đi qua schema `PredictionRecord` hiện hành. Quy tắc dùng đúng vị trí cột đã kiểm tra, không reorder hay điền cột.

## Calibration và anomaly score

Mock để `confidence` và `anomaly_score` ở `None`. Khi xuất record bằng `model_dump(exclude_none=True)`, hai field này được bỏ qua. Phép so sánh hai feature chỉ chọn nhãn fixture. Alert Rules nhận policy dành riêng cho fixture, có một label rule cho `MOCK_SIGNAL`, severity `fixture_only`, `min_confidence=None`, `confidence_calibrated=False` và anomaly rule tắt.

## Kiểm thử nội bộ

`tests/api/test_mock_predictor.py` kiểm tra schema, thứ tự và số lượng output, hàng lặp, tính tái lập và input lỗi. Integration test gọi Alert Rules với policy fixture, tạo `DetectionEvent` từ prediction và alert decision, rồi dùng `EventService` và `EventRepository` để ghi, đọc và lọc hai event trên SQLite tạm. Fixture cấp event ID, timestamp UTC và source `synthetic_fixture`. Luồng này chỉ chạy trong test.

Baseline tại commit APP-08 `5f70a55` trên Python 3.11.9 trong `.venv` đạt 157/157.

- `python -m pytest tests -v` đạt 183/183 sau thay đổi, gồm 157 test case cũ và 26 test case APP-09. Cả hai lần chạy đều có một cảnh báo deprecation của Starlette TestClient liên quan đến httpx.
- `python -m pip check`, `python -m compileall -q src tests` và `git diff --check` đều thành công.

## Bàn giao cho APP-10

Sau khi xác nhận S0, G2 và G3, APP-10 sẽ nhận Predictor, preprocessor và metadata tương thích từ AI/DATA. APP cần kiểm tra schema version, tên/thứ tự/dtype của feature, model version và canonical label mapping trước khi kết nối. Call site APP-10 sẽ truyền batch đúng định dạng của Predictor được bàn giao và kiểm tra từng record theo contract chung. Chỉ sử dụng confidence khi metadata xác nhận calibration cho đúng model version. Nếu có anomaly score, cần thống nhất chiều và miền giá trị trước khi cấu hình Alert Rules.

- **S0** cần cả ba bên xác nhận feature/label schema, model input/output và prediction/event contract.
- **G2** cần DATA bàn giao manifest Train/Validation/Test, seed, chiến lược split, bằng chứng kiểm tra leakage và preprocessing fit trên Train.
- **G3** cần AI bàn giao Predictor API, model artifact và version, metadata khớp feature schema và label mapping, output schema cùng evaluation report có thể tái lập.
