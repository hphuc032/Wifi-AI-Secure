# APP-07 Backend Services

## Ranh giới các lớp

- HTTP (`src/api/main.py`, `src/api/routes.py`) cấu hình FastAPI, validate request, cung cấp dependency và chuyển exception thành HTTP response. `get_event_service` nhận repository qua `get_event_repository`, nên dependency override từ APP-04 vẫn hoạt động.
- Service (`src/api/services.py`) điều phối thao tác với event đã validate. Có thể khởi tạo `EventService(repository)` độc lập với FastAPI và dùng repository giả lập trong unit test.
- Repository (`src/database/repository.py`) sở hữu SQL, lọc và phân trang, chuẩn hóa timestamp, chuyển đổi dữ liệu và transaction SQLite.

## Service API

- `create_event(event: DetectionEvent) -> DetectionEvent` chuyển event đã validate cho `insert_event` và trả lại bản ghi đã lưu. `predicted_label`, `confidence` và `alert` đi qua service theo giá trị đầu vào.
- `get_event(event_id: str) -> DetectionEvent` truy vấn theo ID và phát sinh `EventNotFound` khi repository trả `None`.
- `list_events(limit=50, offset=0, *, predicted_label=None, alert=None) -> list[DetectionEvent]` chuyển các tham số cho repository. Bộ lọc nhãn khớp chính xác và `alert=False` là một điều kiện lọc hợp lệ. Repository lọc trước khi phân trang và sắp xếp theo `timestamp DESC, event_id DESC`.

## Ánh xạ lỗi

Service truyền tiếp exception đã được định kiểu từ repository. HTTP sở hữu status code và thông điệp gửi cho client.

- `DuplicateEventError` → 409, `Event ID already exists`.
- `EventNotFound` → 404, `Event not found`.
- `DatabaseUnavailable` → 503, `Event storage unavailable`.
- Các lỗi lưu trữ còn lại thuộc `DatabaseError`, gồm `EventIntegrityError` → 500, `Event storage error`.
- `InvalidEventError` → 422, `Event cannot be stored`. Lỗi validation tại FastAPI tiếp tục trả 422 với `loc`, `msg` và `type`.

Handler sử dụng thông điệp cố định cho lỗi lưu trữ và chỉ ghi tên lớp exception khi log lỗi storage. Exception lập trình ngoài các kiểu đã định nghĩa tiếp tục truyền lên.

## Transaction và tương thích APP-04

FastAPI lifespan tiếp tục khởi tạo database qua thread pool. Repository dùng connection riêng cho từng thao tác, đóng connection khi kết thúc và commit hoặc rollback trong transaction do repository quản lý. Startup tiếp tục chuẩn hóa timestamp legacy trong transaction `BEGIN IMMEDIATE`. Khi tạo event, `INSERT ... RETURNING` và giải mã bản ghi nằm trong cùng transaction. Primary key tiếp tục quyết định kết quả khi ghi trùng đồng thời.

APP-07 thêm bước điều phối giữa HTTP và repository. `GET /`, `GET /health`, `POST /events` (201), `GET /events/{event_id}` (200 hoặc 404, hỗ trợ ID chứa `/`) và `GET /events` giữ response APP-04. `limit` mặc định 50, phạm vi 1–100. `offset` mặc định 0, phạm vi 0–`2**63 - 1`. Query `predicted_label` và `alert` giữ validation hiện hành. Health tiếp tục trả 200 khi startup storage thất bại. Dashboard, History và Alerts tiếp tục dùng contract hiện có.

`CreateDetectionEvent` áp dụng quy tắc path-safe của [APP-04](APP-04_SQLITE_API.md#http-api) cho ID mới: POST không hợp lệ trả 422 trước khi service hoặc repository được gọi, và repository validate lại bằng cùng model trước khi ghi để bảo vệ cả caller ngoài HTTP. `DetectionEvent` tiếp tục dùng contract hiện có khi đọc SQLite và trả response, nên ID legacy `.` hoặc `..` không làm hỏng trang danh sách/lọc. Dữ liệu và ID cũ được bảo toàn; xem giới hạn path của GET chi tiết và phương án migration riêng tại APP-04.

## Bàn giao APP-08 và APP-09

- APP-08 sở hữu cấu hình alert rules và metrics placeholder. Event service hiện lưu `alert` đã được cung cấp. Nhóm xác nhận severity, threshold và lifecycle trước khi đưa các quyết định đó vào luồng xử lý.
- APP-09 có thể đặt bước điều phối Mock Predictor ở tầng service, trước khi hình thành `DetectionEvent` đã validate. `create_event` là điểm bàn giao event đã hoàn chỉnh cho persistence. Adapter và integration test mock thuộc APP-09.
- G0 cần nhóm xác nhận ownership, Python/dependency policy và event contract. S0 cần nhóm xác nhận feature order, canonical label mapping, model input/output và cách prediction được ánh xạ vào event, gồm ý nghĩa của `confidence` tùy chọn. Các thay đổi shared contract cần review chung. Kết quả regression APP-07 là bằng chứng kiểm thử Application, còn xác nhận gate thuộc nhóm.

## Bằng chứng kiểm thử

Nhánh `feature/app-07-backend-services` bắt đầu tại APP-06 `3683d94` với working tree sạch. Các lệnh Python chạy trong `.venv` hiện có, Python 3.11.9.

- `python -m pytest tests -v` đạt baseline **101 passed**, final **117 passed, 0 failed, 0 skipped**. Có 16 ca mới gồm 11 ca unit service và 5 ca HTTP. Suite hiện có kiểm tra rollback, concurrent duplicate, timestamp legacy, lọc/phân trang với SQLite thực và Streamlit views với fixture tổng hợp.
- `python -m pip check`, `python -m compileall -q src tests` và `git diff --check` đạt. File mới được kiểm tra riêng về whitespace.
- SHA-256 của `json.dumps(app.openapi(), sort_keys=True).encode()` giống nhau trước và sau refactor (`4c0ca6b0ee972cd09f0b72a2e6b8433f0ba173aae033d0b6a02ee173ffd9ee5e`).
- Cả hai lần chạy pytest báo một cảnh báo deprecation từ Starlette `TestClient` khi dùng `httpx`. Dependency policy tiếp tục theo G0.
