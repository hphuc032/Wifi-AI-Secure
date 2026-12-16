# Demo WiFi-AI Secure trên localhost

Chạy từ thư mục gốc repository để Streamlit đọc `.streamlit/config.toml`.
Dùng hai cửa sổ PowerShell và cùng môi trường Python 3.11.9. Nếu chưa có
môi trường, xem [hướng dẫn cài đặt](DOC_02_APP_GUIDE.md). Ví dụ dưới dùng
`.venv-xgb` hiện có. Không cần model hoặc quyền truy cập AWID3 cho demo UI.

## Cửa sổ 1 · API và SQLite tách biệt

```powershell
$py = '.\.venv-xgb\Scripts\python.exe'
& $py -V
$demo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
$env:WIFI_AI_SQLITE_PATH = Join-Path $demo.FullName 'ui-demo.sqlite3'
& $py -m uvicorn src.api.main:app --host 127.0.0.1 --port 18791
```

Kiểm tra Uvicorn khởi động thành công. Nếu cổng bị chiếm, dừng tại đây để
tránh ghi vào API khác. Giữ nguyên đường dẫn SQLite nếu cần kiểm tra restart.

## Cửa sổ 2 · Dashboard

```powershell
$py = '.\.venv-xgb\Scripts\python.exe'
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:18791'
& $py -m streamlit run src/app/main.py --server.address=127.0.0.1 --server.port=18792 --server.headless=true --browser.gatherUsageStats=false
```

Mở http://127.0.0.1:18792. Xác nhận Tổng quan hiển thị 0 sự kiện trên DB mới.
Chọn MOCK / DEMO để xem fixture trong bộ nhớ. Ba trang có bộ chọn nguồn là
Tổng quan, AI Detection và Attack History. History và Alerts luôn đọc API.

## Tùy chọn · Lưu fixture có sẵn vào DB demo

Chỉ dùng với API demo vừa khởi động. Chạy một lần từ cửa sổ PowerShell thứ ba
ở gốc repository. Fixture giữ nguyên nhãn, ID và nguồn `synthetic_mock`.

```powershell
@'
import httpx
from src.app.mock_events import load_mock_events

with httpx.Client(base_url="http://127.0.0.1:18791", trust_env=False) as client:
    if client.get("/events").raise_for_status().json() != []:
        raise SystemExit("Expected an empty demo database")
    for event in load_mock_events():
        client.post("/events", json=event.model_dump(mode="json")).raise_for_status()
    print(client.get("/dashboard/event-summary").raise_for_status().json())
'@ | & .\.venv-xgb\Scripts\python.exe -
```

- Chọn Dữ liệu đã lưu và nhấn làm mới. Đối chiếu KPI với JSON từ API.
  Non-alert Events là số sự kiện không có cờ cảnh báo. Không kết luận an toàn.
  Fixture chỉ có một ngày UTC nên mỗi chuỗi thời gian có một điểm.
- Tab Cảnh báo phân nhóm theo nhãn trong tối đa 10 sự kiện gần nhất.
  Hai tab Nhãn và Nguồn dùng thống kê toàn DB. Bảng nhanh hiện tối đa năm hàng.
  Mở bảng đầy đủ bên dưới để xem ID và provenance.
- Nhập `MOCK_SIGNAL` ở Tổng quan rồi nhấn Enter. Kiểm tra bộ lọc Detection
  History, chi tiết từng ID và đối chiếu Alert Management với cờ alert.
  Quay lại Tổng quan và chọn **Xem tất cả** để bỏ lọc nhãn. Cả hai thao tác
  mở trang đầu của Detection History với trạng thái cảnh báo **Tất cả**.
- Model Evaluation giữ trạng thái chờ báo cáo. CSV Offline chỉ kiểm tra hai
  cột demo `demo_count,demo_signal`. Không gửi CSV vào predictor.
- Khi API lỗi, kiểm tra cổng và biến môi trường rồi làm mới. Không tự chuyển
  nguồn. Dừng cả hai tiến trình bằng Ctrl+C. Đóng các phiên PowerShell và
  chỉ dọn thư mục demo tạm đã tạo khi không cần kiểm tra persistence.

Xem [runbook AWID3](APP_AWID3_EXPERIMENTAL_RUNBOOK.md) cho quy trình riêng
đã cấp quyền. Không dùng DB demo trên làm DB replay. Không bật live capture,
suy luận chính thức hoặc thay đổi các gate.
