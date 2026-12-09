# APP-06 · Alert Management

**Alert Management** đọc các detection event đã lưu trong SQLite qua FastAPI. Cờ
`alert=true` cho biết event đã được đánh dấu cảnh báo. Các trạng thái xử lý như
`acknowledged` và `resolved` thuộc vòng đời riêng và đang chờ nhóm quyết định.

## Chạy API và Streamlit

Chạy từ gốc repository với Python 3.11.9 và môi trường `.venv` đã cài
`requirements-app.txt`. Đặt đường dẫn tuyệt đối đến database APP-04 cần xem.

```powershell
$env:WIFI_AI_SQLITE_PATH = Join-Path $env:LOCALAPPDATA 'Wifi-AI-Secure/dev.sqlite3'
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Mở terminal thứ hai.

```powershell
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:8000'
.\.venv\Scripts\python.exe -m streamlit run src/app/main.py --server.address 127.0.0.1 --server.port 8501
```

Mở `http://127.0.0.1:8501` và chọn **Alert Management**. Để kiểm thử thủ công,
có thể chủ động gửi fixture tổng hợp với `alert=true` vào database thử nghiệm
qua `POST /events` theo [ví dụ APP-04](APP-04_SQLITE_API.md#http-api).

## Danh sách và chi tiết

- Trang chỉ gửi `GET /events?alert=true&limit=…&offset=…`. SQLite lọc trước khi
  áp dụng `LIMIT` và `OFFSET`, sắp timestamp mới nhất trước rồi dùng `event_id`
  giảm dần khi timestamp trùng.
- Bảng hiển thị ID, thời gian UTC, nhãn dự đoán, nguồn, tên và phiên bản model,
  cờ alert và confidence nếu có. Confidence thiếu hoặc `null` hiển thị ô trống.
- Chọn 10, 25 hoặc 50 dòng mỗi trang. API trả thêm tối đa một event để xác định
  còn trang sau. Đổi kích thước sẽ về trang đầu. Event được ghi giữa hai lượt
  tải có thể làm dịch vị trí phân trang.
- Chọn ID trong **Chi tiết cảnh báo** để xem bản ghi của trang hiện tại, gồm
  cả `details`. Thao tác đọc danh sách và chi tiết dùng cùng luồng GET.

## Dữ liệu rỗng và lỗi

- Database rỗng hoặc chỉ có event `alert=false` đều hiển thị thông báo chưa có
  cảnh báo. Nếu trang sau trở thành rỗng, nút **Trang trước** vẫn dùng được.
- Timeout, lỗi kết nối, HTTP lỗi và phản hồi không hợp lệ có thông báo riêng.
  Timeout là 5 giây cho mỗi thao tác mạng. Dữ liệu sai schema, sai thứ tự, ID
  trùng hoặc event trái bộ lọc làm trang báo lỗi.
- Streamlit ghi warning vận hành khi tải thất bại. Warning dùng thông báo cố
  định hoặc mã HTTP, tránh đưa nội dung phản hồi và dữ liệu event vào log.

## Quyết định chờ S0 và bàn giao

Wave 1.4 đề cập event contract, trạng thái alert và log. Shared contract hiện
mô tả cờ `alert` và chưa định nghĩa lifecycle hay audit log. S0 cần xác nhận
event contract, quy ước `source` và cách biểu diễn confidence vắng mặt. Nếu nhóm
duyệt lifecycle, phương án tối thiểu là lưu trạng thái riêng theo `event_id` và
ghi transition cùng audit record trong một transaction. Trước khi triển khai,
nhóm cần chốt trạng thái khởi tạo cho dữ liệu cũ, transition hợp lệ, quyền và
danh tính người thao tác, chính sách xung đột hoặc retry, dữ liệu audit và thời
gian lưu, cũng như migration và API ghi tương ứng.

- **APP-07** dùng luồng đọc hiện có. Nếu thay đổi repository, giữ ý nghĩa lọc
  trước phân trang, thứ tự ổn định, timestamp UTC và ánh xạ lỗi API. Lifecycle
  persistence phụ thuộc các quyết định và migration được duyệt.
- **APP-08** phụ trách alert rules và cấu hình. Khi tích hợp, policy quyết định
  cờ `alert` lúc tạo event. Giao diện đọc cờ đã lưu và hiển thị label cũng như
  confidence do bản ghi cung cấp.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q src tests
git diff --check
```

Test APP-06 nối Streamlit AppTest tới FastAPI TestClient và SQLite file tạm,
dùng fixture tổng hợp đã ghi qua API. Test xác minh lọc trước phân trang, thứ tự
và chi tiết, confidence thiếu hoặc null, database rỗng hoặc chỉ có event thường,
và file SQLite giữ nguyên sau khi mở và thao tác trên trang. Lỗi HTTP, timeout,
kết nối và payload sai được mô phỏng tại ranh giới HTTP.
