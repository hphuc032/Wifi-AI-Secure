# APP-01 API/UI Skeleton và SQLite Schema Draft

Wave 0.2 · Application · Nhánh `feature/app-01-skeleton` từ APP-00 `65930ff` trên `feature/dashboard`.

## API và UI

`src/api/main.py` khởi tạo FastAPI và đăng ký router trong `src/api/routes.py`. API tiếp tục phục vụ `GET /` và `GET /health` với cùng response của APP-00. Streamlit giữ bốn trang Tổng quan, AI Detection, Model Evaluation và Attack History ở chế độ placeholder.

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app
.\.venv\Scripts\python.exe -m streamlit run src/app/main.py
```

## Mapping từ shared contract

- `PredictionRecord` nhận `predicted_label`, `model_name` và `model_version` dưới dạng chuỗi có nội dung. Schema giữ nguyên label do producer cung cấp. Mapping canonical thuộc DATA/AI.
- `confidence` có thể được bỏ qua hoặc truyền `null`. Khi có giá trị, trường này nhận xác suất hữu hạn trong `[0, 1]`. Có thể dùng `model_dump(exclude_none=True)` khi cần bỏ các trường tùy chọn khỏi payload.
- `anomaly_score` là trường tùy chọn riêng trên prediction, nhận số hữu hạn và có thể âm. Hướng và miền điểm cần được ghi theo model khi tích hợp.
- `DetectionEvent` dùng các trường classification chung và yêu cầu Application cung cấp `event_id`, `timestamp`, `source`, `alert` và `details`. Timestamp ISO-8601 cần múi giờ rõ ràng. `source` phải phân biệt dữ liệu replay offline với dữ liệu capture được cấp phép. `details` là một JSON object, có thể rỗng.
- Application truyền `alert` dưới dạng boolean rõ ràng. Schema chỉ kiểm tra dữ liệu, nên confidence cao vẫn có thể đi cùng `alert: false`. APP-01 chưa triển khai logic tạo ID, timestamp, ingestion hay alert policy.

## SQLite draft

`src/database/schema.sql` định nghĩa bảng `detection_events` ở chế độ `STRICT`. `event_id` là khóa chính, timestamp lưu dạng ISO-8601 text, confidence vắng mặt lưu `NULL`, alert lưu `0/1` và details lưu JSON object dưới dạng text. Pydantic kiểm tra múi giờ trước khi lưu. DDL kiểm tra khóa, kiểu SQLite, khoảng confidence, giá trị alert và cấu trúc JSON.

SQLite tự tạo unique index cho khóa chính `event_id`. Draft chỉ có index này. Cột `timestamp` giữ offset khi lưu và DDL chỉ kiểm tra chuỗi có nội dung. `ORDER BY timestamp` sắp xếp theo văn bản. Ví dụ, `2026-01-01T07:00:00+07:00` xảy ra lúc `00:00:00Z`, sớm hơn `2026-01-01T01:00:00Z`, nhưng đứng sau chuỗi đó khi sắp tăng dần theo văn bản. Đề xuất APP-04 chuyển timestamp sang UTC tại ranh giới ghi SQLite và dùng định dạng ISO-8601 có độ chính xác cố định trước khi sắp xếp hoặc lập index theo thời gian. Shared event contract tiếp tục chấp nhận timestamp ISO-8601 có múi giờ.

Cần SQLite từ 3.37 với các hàm JSON có sẵn. Test chạy trên SQLite 3.45.1 và áp dụng DDL vào `:memory:`. FastAPI và Streamlit vẫn chạy độc lập với SQLite. Tổ chức migration, kết nối lưu trữ và endpoint nhận dữ liệu thuộc APP-04.

## Kiểm thử và review

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

Bộ test bao gồm 6 test APP-00, validation prediction/event bằng fixture tổng hợp và kiểm tra SQLite in-memory. Test xác nhận round-trip Unicode, confidence `NULL`, alert tường minh, ID trùng và dữ liệu vi phạm constraint.

- Gate S0 cần xác nhận quy ước giá trị `source`, cách truyền confidence khi vắng mặt và cách biểu diễn anomaly trong event khi có tích hợp.
- Khi review APP-04, chốt quy tắc sinh ID, định dạng UTC lưu trữ, thứ tự khi trùng timestamp và cách áp dụng migration.
- APP-00 đã có cảnh báo deprecation liên quan đến Starlette TestClient và `httpx`. Việc đổi dependency cần team review.
