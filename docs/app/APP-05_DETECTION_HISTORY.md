# APP-05 · Detection History

Mục **Detection History** đọc sự kiện đã lưu trong SQLite qua FastAPI. Các mục **Tổng quan**, **AI Detection**, **Model Evaluation** và **Attack History** tiếp tục phục vụ luồng APP-03. History hiển thị trường `source` để người dùng nhận biết nguồn được khai báo, ví dụ `synthetic_mock` cho sự kiện tổng hợp. Việc lưu một sự kiện không xác nhận nguồn hoặc kết quả phát hiện.

## Chạy API và Dashboard

Chạy từ gốc repository với Python 3.11.9. Nếu chưa có môi trường, tạo `.venv` bằng `python -m venv .venv` rồi cài `requirements-app.txt` bằng pip của môi trường đó.

Terminal API chọn đường dẫn tuyệt đối đến file SQLite. Dùng đường dẫn file APP-04 hiện có nếu muốn xem lại các sự kiện đã lưu.

```powershell
$env:WIFI_AI_SQLITE_PATH = Join-Path $env:LOCALAPPDATA 'Wifi-AI-Secure/dev.sqlite3'
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Terminal Dashboard trỏ đến API đang chạy với đúng file SQLite đó.

```powershell
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:8000'
.\.venv\Scripts\python.exe -m streamlit run src/app/main.py --server.address 127.0.0.1
```

Mở địa chỉ Streamlit in ra, thường là `http://127.0.0.1:8501`, rồi chọn **Detection History**. Dashboard mặc định kết nối API ở `http://127.0.0.1:8000`. Khi API khởi tạo một database mới, History sẽ báo chưa có sự kiện. Nếu cần dữ liệu để kiểm thử thủ công, chủ động gửi fixture tổng hợp có trường `source` phù hợp qua `POST /events` theo [ví dụ APP-04](APP-04_SQLITE_API.md#http-api). Thao tác mở History chỉ gửi GET.

## Bộ lọc, phân trang và chi tiết

- Nhập `predicted_label` chính xác, có phân biệt hoa thường, hoặc để trống. Chọn tất cả, có cảnh báo hoặc không có cảnh báo theo giá trị `alert` đã lưu.
- Chọn 10, 25 hoặc 50 dòng mỗi trang. Đổi bộ lọc hoặc kích thước trang sẽ về trang đầu. Bảng hiển thị giờ UTC và sắp xếp mới nhất trước, dùng `event_id` giảm dần khi timestamp trùng.
- Chọn ID trong **Chi tiết sự kiện** để xem toàn bộ bản ghi đã trả về cho trang hiện tại, gồm cả `details` và `confidence` nếu có.
- Dashboard báo riêng khi database trống, bộ lọc không khớp, API lỗi HTTP, kết nối thất bại, quá thời gian chờ hoặc response không hợp lệ. Timeout HTTP được cấu hình 5 giây cho mỗi thao tác mạng.

`GET /events` của APP-05 nhận hai query tùy chọn `predicted_label` và `alert=true|false`, kết hợp bằng AND khi dùng đồng thời. SQLite áp dụng bộ lọc trước khi phân trang. Response vẫn là mảng `DetectionEvent` với giới hạn APP-04 từ 1 đến 100. Dashboard yêu cầu thêm một hàng để xác định còn trang sau.

Phân trang dùng offset. Nếu có bản ghi mới giữa các lượt đọc, thứ tự trên các trang đã xem có thể dịch chuyển. APP-05 hỗ trợ lọc nhãn và cảnh báo. Khoảng thời gian và tổng số bản ghi nằm ngoài phạm vi triển khai này.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q src tests
git diff --check
```

Test History chạy Streamlit AppTest qua FastAPI TestClient và SQLite file tạm cho các luồng thành công. Timeout, lỗi kết nối và phản hồi không hợp lệ được mô phỏng tại ranh giới HTTP. Fixture chỉ chứa sự kiện tổng hợp.
