# APP-04 · SQLite Persistence và FastAPI API

APP-04 (Wave 1.2) lưu và truy xuất `DetectionEvent` đã được Application cung cấp ID và timestamp. Dùng sự kiện tổng hợp để kiểm thử theo master plan. Shared contract giữ nguyên. Trạng thái nghiệm thu nhóm còn chờ review và merge.

## Kiến trúc và cấu trúc file

- `src/api/main.py` cấu hình app, khởi tạo storage qua lifespan và ánh xạ lỗi HTTP.
- `src/api/routes.py` khai báo endpoint và dependency `get_event_repository`.
- `src/api/schemas.py` cung cấp `CreateDetectionEvent` cho request tạo mới và kiểm tra trước khi ghi; `DetectionEvent` dùng cho response và đọc dữ liệu đã lưu.
- `src/database/repository.py` thực hiện initialize, insert, get và list qua `sqlite3`.
- `src/database/schema.sql` cung cấp DDL tương thích APP-01.
- `tests/api/test_event_persistence.py` kiểm tra repository và HTTP qua SQLite file tạm.

Repository giữ đường dẫn tuyệt đối. Mỗi thao tác mở connection trong thread thực thi, đóng connection sau thao tác và để SQLite điều phối ghi đồng thời. Request chỉ mở database đã tồn tại. Có thể truyền `create_app(database_path=...)` và override `get_event_repository` qua `app.dependency_overrides` với một repository test đã được khởi tạo.

## Schema và timestamp

Bảng `detection_events` dùng chế độ `STRICT` và giữ khóa chính `event_id`. Các trường `timestamp`, `source`, `predicted_label`, `model_name`, `model_version`, `alert` và `details` là bắt buộc. `confidence` nhận SQL NULL hoặc xác suất trong [0, 1]. `alert` lưu 0/1, `details` lưu JSON object dạng UTF-8. Cần SQLite 3.37 trở lên với các hàm JSON.

Repository chuyển timestamp có offset sang UTC và lưu chính xác tới microsecond với sáu chữ số cố định, ví dụ `2026-01-01T00:00:00.000000+00:00`. `2026-01-01T07:00:00+07:00` và `2026-01-01T00:00:00Z` cho cùng giá trị lưu. API trả timestamp UTC timezone-aware. SQL sắp xếp `timestamp DESC, event_id DESC`; limit và offset được áp dụng trong SQLite. Schema giữ index khóa chính của APP-01.

## Khởi tạo và transaction

FastAPI lifespan tạo thư mục cha khi cần, chạy `CREATE TABLE IF NOT EXISTS` và chuẩn hóa timestamp APP-01 có định dạng cũ trong cùng transaction. Khởi tạo lại giữ hàng đang có. Timestamp cũ không chuyển đổi được sẽ hủy transaction khởi tạo và báo lỗi storage. Import app chỉ dựng cấu hình.

Insert dùng tham số SQL và trả hàng vừa lưu sau khi commit. Lỗi ghi hoặc lỗi khi dựng lại event trước commit gây rollback. SQLite kiểm tra ID trùng ngay trong thao tác insert, kể cả khi ghi đồng thời. Event cũ giữ nguyên khi API trả 409.

## HTTP API

- `GET /` trả thông tin dịch vụ. `GET /health` báo tiến trình API đang hoạt động.
- `POST /events` nhận một DetectionEvent và trả 201 cùng event đã lưu.
- `GET /events/{event_id}` trả 200 và một DetectionEvent nếu tìm thấy.
- `GET /events?limit=50&offset=0` trả 200 và mảng DetectionEvent. Limit hợp lệ từ 1 đến 100. Offset là số nguyên từ 0 đến giới hạn SQLite signed 64-bit. Trang rỗng trả `[]`. Event mới ghi giữa các lần đọc có thể làm thay đổi vị trí trang.
- `GET /docs` và `GET /openapi.json` cung cấp mô tả API.

Khi tạo mới, `event_id` phải là chuỗi không rỗng, không chứa whitespace, gồm các ký tự chữ/số Unicode, dấu kết hợp Unicode hoặc `-`, `_`, `.`, `~`; dấu `/` được phép phân cách các segment, ví dụ `event/a` và `fixture/1`. Segment rỗng, `.` và `..` không hợp lệ. Backslash, ký tự điều khiển/format, dấu `%`, khoảng trắng và punctuation URL khác cũng bị từ chối. UUID không bắt buộc. Các ID hợp lệ được giữ nguyên khi lưu; client HTTP cần percent-encode ký tự Unicode trong path. `CreateDetectionEvent` áp dụng policy này ở POST (trả 422 cho request không hợp lệ) và được repository dùng để validate lại mọi event trước khi mở connection ghi, kể cả instance đã bị sửa hoặc tạo không qua validation. Giới hạn này giúp một ID mới có cùng ý nghĩa sau khi client và HTTP stack chuẩn hóa URL.

Khi đọc, `DetectionEvent` giữ contract chuỗi ID không rỗng hiện có và tiếp tục validate các trường dữ liệu khác; policy path-safe chỉ dành cho ghi mới. Database legacy chứa ID `.` hoặc `..` vẫn mở lại được, đọc qua repository và `GET /events` (gồm lọc/phân trang) trả đầy đủ dữ liệu, không làm hỏng cả trang. Không đổi tên, xóa hoặc migrate ID cũ; bước chuẩn hóa timestamp hiện hành vẫn giữ nguyên. GET chi tiết ID legacy có thể chịu chuẩn hóa URL của client/proxy, nên dùng danh sách hoặc repository khi không thể giữ nguyên path. Nếu cần chuẩn hóa legacy IDs, hãy thiết kế migration riêng có kiểm kê va chạm khóa và cập nhật tham chiếu trước khi chạy.

Ví dụ body cho `POST /events`.

```json
{
  "event_id": "synthetic-001",
  "timestamp": "2026-01-01T07:00:00+07:00",
  "source": "synthetic_offline",
  "predicted_label": "Synthetic_Class",
  "model_name": "fixture",
  "model_version": "0.1",
  "alert": false,
  "details": {"message": "Dữ liệu mẫu"}
}
```

Response 201 và GET chi tiết của event này.

```json
{
  "event_id": "synthetic-001",
  "timestamp": "2026-01-01T00:00:00Z",
  "source": "synthetic_offline",
  "predicted_label": "Synthetic_Class",
  "confidence": null,
  "model_name": "fixture",
  "model_version": "0.1",
  "alert": false,
  "details": {"message": "Dữ liệu mẫu"}
}
```

### Lỗi

- 404 khi thiếu event. Ví dụ `{"detail":"Event not found"}`.
- 409 khi đã có ID. Ví dụ `{"detail":"Event ID already exists"}`.
- 422 cho request không hợp lệ hoặc event không thể biểu diễn trong SQLite. Lỗi validation mô tả vị trí và loại lỗi.
- 503 khi storage không truy cập được, đang khóa hoặc hết dung lượng. Ví dụ `{"detail":"Event storage unavailable"}`.
- 500 khi SQLite gặp lỗi integrity ngoài duplicate hoặc lỗi nội bộ. Lỗi storage trả `{"detail":"Event storage error"}`. Lỗi bất ngờ do FastAPI xử lý với debug tắt.

Thông báo storage gửi client chỉ có nội dung cố định. Log của storage ghi loại lỗi. Nếu khởi tạo thất bại, sửa nguyên nhân và khởi động lại API để chạy lại lifespan.

## Chạy development và kiểm thử

Mặc định file nằm ở `~/.wifi-ai-secure/events.sqlite3`. Đặt biến môi trường tới file SQLite trên đường dẫn tuyệt đối để dùng database riêng. Git đã ignore các đuôi `.db`, `.sqlite` và `.sqlite3`.

```powershell
$env:WIFI_AI_SQLITE_PATH = Join-Path $env:LOCALAPPDATA 'Wifi-AI-Secure/dev.sqlite3'
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q src tests
git diff --check
```

Test tích hợp dùng SQLite file theo `tmp_path`. Test rollback dùng trigger SQLite ghi bảng phụ trước khi tạo lỗi, rồi kiểm tra cả hai bảng. Case timezone đối chiếu trực tiếp chuỗi lưu và thứ tự do SQL trả.

## Giới hạn và bàn giao

- Dashboard APP-03 tiếp tục dùng fixture trong bộ nhớ. APP-04 chỉ ghi event được gửi đến API, chưa chạy inference AWID3, Predictor thật hoặc Alert Engine. API dành cho development cục bộ.
- G0 xác nhận branch, quyền sở hữu, Python/dependency policy và contract chung. S0 xác nhận event/prediction schema, quy ước source và confidence vắng mặt. Quy tắc sinh ID, policy alert và biểu diễn anomaly trong event cần chốt trước khi mở rộng luồng tích hợp liên quan.
- APP-05 dùng GET list và GET chi tiết làm nền cho History UI và bộ lọc.
- APP-06 dùng trường alert tường minh và contract đã chốt để hoàn thiện trạng thái alert và log.
- APP-07 hoàn thiện vòng đời backend và repository theo yêu cầu vận hành của wave đó.
- APP-09 dùng fixture cho model adapter và kiểm thử mapping prediction sang event tại ranh giới Application.
