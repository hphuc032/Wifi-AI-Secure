# DOC-02 — Cài đặt, API và demo APP

Baseline `d85bca8` · Windows x64 · PowerShell 7 · CPython 3.11.9. Chạy từ gốc repository chứa [requirements-app.txt](../../requirements-app.txt). Chỉ dùng dữ liệu tổng hợp trong demo. **Official inference DISABLED. G2/G3/G4 BLOCKED. G5 chưa nghiệm thu.**

## 1. Chọn môi trường

| Mục đích | Dependencies | Điều có thể kiểm chứng |
|---|---|---|
| APP thông thường | requirements-app.txt | FastAPI, SQLite, Streamlit, event nhập tay và MOCK / DEMO trong bộ nhớ. Không cần XGBoost. |
| XGBoost EXPERIMENTAL | requirements-app.txt và [requirements-ai-xgboost.txt](../../requirements-ai-xgboost.txt) trong venv riêng | Fixture synthetic, loader và replay raw/prepared. Cài package không tự cấu hình predictor. |
| Official | Chưa phát hành | Chờ [DATA/AI và phê duyệt tích hợp](APP_G2_INTEGRATION_READINESS.md). Không chuyển scope của fixture. |

### 1.1. Xác nhận Python

Nếu có Windows launcher, chạy `py -0p` để xem các bản cài. Chọn đúng executable. `py -3.11` có thể trỏ sang patch khác. Không đổi hoặc gỡ bản Python đang phục vụ dự án khác.

Nếu chưa có 3.11.9, dùng [Windows installer 64-bit của Python 3.11.9](https://www.python.org/downloads/release/python-3119/) trên máy phù hợp. Đây là bản cũ giữ để tái lập baseline, cần review phiên bản trước triển khai. Ví dụ cài cho tài khoản hiện tại theo [tùy chọn installer](https://docs.python.org/3.11/using/windows.html#installing-without-ui). Chỉ chạy bước này trên máy chưa có Python 3.11 x64 xung đột. Không cần quyền admin hoặc thay PATH.

```powershell
$installer = Join-Path $env:TEMP ("python-3119-" + [guid]::NewGuid() + ".exe")
Invoke-WebRequest 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile $installer
$sig = Get-AuthenticodeSignature -FilePath $installer
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Python Software Foundation') { throw 'Verify installer publisher' }
$install = Start-Process -FilePath $installer -ArgumentList '/quiet InstallAllUsers=0 Include_launcher=0 Include_pip=1 Include_test=0 PrependPath=0' -WindowStyle Hidden -Wait -PassThru
if ($install.ExitCode -ne 0) { throw "Installer exit $($install.ExitCode)" }
```

Cách cài này không thêm launcher. Dùng đường dẫn trực tiếp dưới đây, hoặc thay $base bằng đường dẫn tuyệt đối đã xác minh nếu cài tùy chỉnh. Trong sandbox, LOCALAPPDATA có thể trỏ sang thư mục khác.

```powershell
$base = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
if (!(Test-Path -LiteralPath $base -PathType Leaf)) { throw 'Set $base to the verified interpreter' }
& $base -c "import sys; print(sys.executable,sys.version); sys.exit(0 if sys.version_info[:3]==(3,11,9) and sys.maxsize>2**32 else 1)"
if ($LASTEXITCODE -ne 0) { throw 'Expected CPython 3.11.9 x64' }
```

### 1.2. Tạo venv mới hoặc kiểm tra venv hiện có

Chỉ chạy khối tạo môi trường nếu chưa cài. Chọn app hoặc xgb. Nếu cần cả hai, chạy lần lượt với hai giá trị. Dùng đường dẫn ngoài repo cho XGBoost để không phụ thuộc quy tắc ignore cục bộ. Không có requirements.txt chung ở baseline.

```powershell
$profileName = 'app'  # or 'xgb'
if ($profileName -notin 'app','xgb') { throw 'Unknown profile' }
$dir = if ($profileName -eq 'app') { '.venv' } else { Join-Path $env:LOCALAPPDATA 'WifiAiDemo\venv-xgb' }
if (Test-Path -LiteralPath $dir) { throw 'Existing directory: verify it or choose a fresh path' }
& $base -m venv $dir
if ($LASTEXITCODE -ne 0) { throw 'Cannot create venv' }
$python = Join-Path $dir 'Scripts\python.exe'
$packages = @('-r','requirements-app.txt')
if ($profileName -eq 'xgb') { $packages += @('-r','requirements-ai-xgboost.txt') }
& $python -m pip install --only-binary=:all: @packages
if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
& $python -m pip check
```

Với venv đã có, bỏ qua tạo mới. Dùng đường dẫn tương ứng và kiểm tra trước khi chạy. Các terminal không chia sẻ biến PowerShell. Không cần activate hoặc đổi execution policy.

```powershell
function Test-WifiAppEnvironment([string]$Interpreter) {
    $py = (Resolve-Path -LiteralPath $Interpreter -ErrorAction Stop).Path
    @'
import sys, pip, fastapi, uvicorn, streamlit, httpx
from pathlib import Path

expected = Path(sys.argv[1])
prefix = Path(sys.prefix)
print(sys.executable, sys.version, prefix, sys.base_prefix, pip.__file__, sep="\n")
if not (
    sys.version_info[:3] == (3, 11, 9) and sys.maxsize > 2**32
    and Path(sys.executable) == expected
    and prefix == expected.parents[1] and sys.prefix != sys.base_prefix
    and Path(pip.__file__).is_relative_to(prefix)
):
    raise SystemExit("Check interpreter, venv and pip path")
'@ | & $py - $py
    if ($LASTEXITCODE) { throw 'Check APP environment' }
    & $py -m pip --version
    if ($LASTEXITCODE) { throw 'Check pip' }
    & $py -m pip check
    if ($LASTEXITCODE) { throw 'Check dependencies' }
}
```

Sau khi nạp hàm ở trên, chạy khối tương ứng với từng venv đã cài. Nếu kiểm cả hai nhóm test, chạy cả hai khối. Kiểm tra executable, phiên bản Python, prefix của venv, base_prefix và đường dẫn pip. Đổi đường dẫn nếu đã chọn vị trí khác.

APP-only:

```powershell
Test-WifiAppEnvironment '.\.venv\Scripts\python.exe'
```

XGBoost EXPERIMENTAL:

```powershell
$xgb = Join-Path $env:LOCALAPPDATA 'WifiAiDemo\venv-xgb\Scripts\python.exe'
Test-WifiAppEnvironment $xgb
& $xgb -c "import sklearn, xgboost"
if ($LASTEXITCODE) { throw 'Check XGBoost environment' }
```

## 2. Chạy APP và kiểm tra persistence

Mở ba terminal ở cùng thư mục. Chỉ chạy một API và một Streamlit. Nếu đã chạy quick start trong README, dừng bằng Ctrl+C trước khi chuyển sang DB tạm.

**A — API.** [create_app](../../src/api/main.py) chọn database_path truyền trực tiếp, tiếp đến WIFI_AI_SQLITE_PATH, cuối cùng là ~/.wifi-ai-secure/events.sqlite3. API khởi tạo schema khi startup. Dùng thư mục mới cho demo, không sửa DB cá nhân.

```powershell
$demo = Join-Path $env:TEMP ('wifi-doc02-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $demo -ErrorAction Stop | Out-Null
$env:WIFI_AI_SQLITE_PATH = Join-Path $demo 'events.sqlite3'
Write-Output $env:WIFI_AI_SQLITE_PATH
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

**B — Dashboard.** [Cấu hình UI](../../src/app/api_config.py) đọc API base URL, timeout 5 giây. Dashboard đọc API, không cần biến đường dẫn DB.

```powershell
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:8000'
$env:NO_PROXY = '127.0.0.1,localhost'
.\.venv\Scripts\python.exe -m streamlit run src/app/main.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
```

**C — gửi một event minh họa.** Thực hiện một lần trên DB mới. POST này nhận event đã có nhãn và cờ alert, không gọi AI.

```powershell
$url = 'http://127.0.0.1:8000'
Invoke-RestMethod "$url/health"
Invoke-RestMethod 'http://127.0.0.1:8501/_stcore/health'
Invoke-RestMethod "$url/events"
$event = @{
    event_id='doc02-demo-01'; timestamp='2026-01-02T03:04:05Z'
    source='synthetic_mock'; predicted_label='DEMO_SIGNAL'; confidence=$null
    model_name='demo'; model_version='1'; alert=$true; details=@{}
} | ConvertTo-Json -Depth 4
Invoke-RestMethod "$url/events" -Method Post -ContentType 'application/json' -Body $event
Invoke-RestMethod "$url/events?alert=true&limit=10&offset=0"
Invoke-RestMethod "$url/dashboard/event-summary?source=synthetic_mock"
Invoke-RestMethod "$url/events/doc02-demo-01"
```

Mở [Dashboard](http://127.0.0.1:8501), chọn **Dữ liệu đã lưu**. DB demo mới có 1 event, 1 alert, 0 non-alert, API trả alert_rate=1.0. Tìm doc02-demo-01 trong Tổng quan, Detection History và Alert Management. AI Detection hiển thị kết quả đã lưu. Attack History dùng bộ lọc lịch sử. Tổng quan, AI Detection và Attack History có tùy chọn MOCK / DEMO riêng trong bộ nhớ. Detection History và Alert Management luôn đọc dữ liệu đã lưu. Model Evaluation chưa chứng minh kết quả chính thức.

**Restart:** dừng A bằng Ctrl+C. Tại cùng terminal A, chỉ chạy lại dòng Uvicorn, giữ nguyên WIFI_AI_SQLITE_PATH. Tại C chạy lại GET chi tiết và summary. ID và số lượng phải giữ nguyên. Gửi lại POST cùng ID sẽ nhận 409. Không dùng POST để kiểm tra persistence.

## 3. API và lỗi thường gặp

Xem [Swagger UI](http://127.0.0.1:8000/docs) và [OpenAPI](http://127.0.0.1:8000/openapi.json) khi API đang chạy. Đối chiếu [routes](../../src/api/routes.py), [schemas](../../src/api/schemas.py) và [replay routes](../../src/api/replay_routes.py).

| Method và path | Input và kết quả |
|---|---|
| GET / | 200, tên và phiên bản API. |
| GET /health | 200, trạng thái tiến trình. Kiểm tra thêm GET /events để xác nhận storage. |
| POST /events | JSON như mục 2, 201. Timestamp ISO-8601 có múi giờ. ID không có segment rỗng, dấu chấm đơn hoặc kép. Confidence null hoặc số trong [0,1]. |
| GET /events | 200, danh sách. limit mặc định 50, từ 1 đến 100. offset mặc định 0, không âm. Lọc predicted_label và alert. |
| GET /events/{event_id} | 200 chi tiết hoặc 404. ID replay có thể gồm nhiều segment. |
| GET /dashboard/event-summary | 200, tùy chọn source. Tổng toàn DB theo phạm vi lọc, phân bố nhãn/nguồn, timeline UTC. DB rỗng có alert_rate null. |
| POST /experimental/inference | JSON source, schema_version, preprocessing_version, feature_names, rows theo predictor cấu hình. Tối đa 4.096 hàng, 16 cột, 2 MiB. 201 danh sách event. |
| POST /experimental/replays | text/csv, X-Replay-Manifest và Idempotency-Key. 201 gồm replay_id, checksum, số hàng, trạng thái và provenance. |
| POST /experimental/replays/{replay_id}/batches | JSON start_row từ 0 và row_count 1–256. 200 gồm events, committed_rows, next_row và trạng thái. |
| GET /experimental/replays/{replay_id} | 200 tiến độ và thông tin lỗi an toàn. Không trả CSV đã stage. |

**Auth.** Khi cấu hình experimental_inference hoặc experimental_replay_runtime, factory yêu cầu experimental_inference_token dài ít nhất 32 ký tự ASCII thuộc A–Z, a–z, 0–9, dấu gạch nối hoặc gạch dưới. Client gửi `Authorization: Bearer <token>` qua header. Tạo token ngẫu nhiên riêng mỗi phiên, truyền bí mật phía server, không ghi vào URL, source, ảnh chụp, log hoặc Git. Hai dependency độc lập. Gán một biến token đơn lẻ không tự bật runtime. Cấu hình mặc định không có cả hai.

| HTTP | Cách xử lý |
|---|---|
| 400, 413 | Kiểm Content-Length và giới hạn byte. Guard có thể từ chối header trước auth, đồng thời đếm byte thực khi nhận stream. |
| 401 | Thiếu hoặc sai bearer trên route experimental đã bảo vệ. Không gửi token cho server khác. |
| 404, 409 | Kiểm ID, idempotency key, biên batch và trạng thái. BUNDLE_IDENTITY_MISMATCH yêu cầu đúng bundle đã ghim. Không thay hash để bỏ qua. |
| 422 | Kiểm kiểu, cột, metadata, timestamp, giá trị hữu hạn và filter. |
| 500, 503 | Kiểm quyền ghi DB, đường dẫn và startup runtime. Route experimental chưa cấu hình có thể trả 503. Với lỗi ghi inference, đối chiếu detail.persisted_event_ids nếu có. [Inference](APP-INT-03_INFERENCE_ORCHESTRATION.md) không idempotent. Không retry mù. |

## 4. Synthetic replay XGBoost

[PR #30](https://github.com/hphuc032/Wifi-AI-Secure/pull/30) đã merge vào develop tại `99d0aab`. Làm theo [hướng dẫn demo hai tiến trình](APP_LOCAL_DEMO_GUIDE.md) để cấu hình runtime, bearer và fixture.

1. Trong venv XGBoost riêng, dùng [AI handoff](../ai/AI_APP12_RUNTIME_HANDOFF.md) và [fixture generator](../../tests/models/fixtures/app12_model_artifact.py) để tạo bộ synthetic ngoài repo. Chỉ dùng dữ liệu do generator của bản code đã review tạo. Không dùng model nhận từ client.
2. Phía server cấu hình [ReplayRuntimeConfig](../../src/api/replay_runtime.py) với xgboost.model, manifest.json, mapping.json, state.json và AlertPolicy khớp model, version và canonical labels. Truyền vào create_app cùng token và DB riêng. [Loader](../ai/AI_MODEL_ARTIFACT_LOADER.md) kiểm fingerprint model, mapping và state. Manifest client chỉ là khai báo.
3. Theo [contract replay](APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md), gửi CSV UTF-8 tối đa 1 MiB, 10.000 hàng dữ liệu, 16 KiB mỗi dòng. Đúng 16 feature_00 đến feature_15 theo thứ tự, float64 hữu hạn, không có axis_16. X-Replay-Manifest tối đa 8 KiB, Idempotency-Key gồm 32 ký tự hex thường. Raw transform một lần mỗi lần xử lý batch, prepared không transform lại. **CSV Offline hai cột demo_count và demo_signal chỉ validate**, không phải input replay.
4. Với ba hàng, gửi lần lượt `{"start_row":0,"row_count":1}` và `{"start_row":1,"row_count":2}`. Đối chiếu GET trạng thái và event ID dạng replay/{replay_id}/{row_index} trên UI. Alerts chỉ hiển thị hàng có alert=true. Không suy severity hoặc confidence từ tên nhãn.
5. Khi mất phản hồi, đọc trạng thái trước. Retry cùng key và cùng nội dung khi tạo, đúng biên batch khi đọc lại. PARTIAL giữ prefix, tiếp tục từ next_row. FAILED cần chính sách reset. COMPLETED xóa payload CSV, giữ event và mapping. Không sửa DB để ép tiếp tục.

## 5. Tests và phạm vi đã kiểm chứng

Chạy từ gốc repo. APP-only chạy khối đầu. Chạy cả hai khối để kiểm đủ API và APP. Hai module sử dụng fixture cần scikit-learn và XGBoost. Điều chỉnh đường dẫn nếu venv nằm ở nơi khác.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py --ignore=tests/app/test_replay_dashboard_e2e.py -q --tb=short
```

```powershell
$xgb = Join-Path $env:LOCALAPPDATA 'WifiAiDemo\venv-xgb\Scripts\python.exe'
& $xgb -m pip check
& $xgb -m pytest tests/api/test_replay_runtime.py tests/app/test_replay_dashboard_e2e.py -q --tb=short
```

Kiểm tra từng interpreter theo mục 1.2 trước khi chạy test. TestClient không chứng minh demo qua hai tiến trình.

Đã chạy Uvicorn và Streamlit riêng bằng .venv, kiểm health, HTTP trang gốc Streamlit, OpenAPI, POST/GET event, summary, lỗi 404/409/422/503 và đọc lại sau restart API trên DB tạm. Client kiểm tra tự động dùng httpx. Chưa xác minh giao diện bằng trình duyệt trong lượt DOC-02, cài interpreter và dependencies từ máy sạch, hoặc trình tự thao tác thủ công trong hướng dẫn demo.

## 6. Troubleshooting, bảo mật và dọn dẹp

- Không tìm thấy py hoặc sai patch: dùng $base tuyệt đối và kiểm sys.version. Nếu thiếu wheel, kiểm x64, phiên bản, nguồn package và requirements. Không tự đổi pins hoặc tự dùng Python khác.
- Cổng bận: kiểm tra tiến trình đang chạy, không dừng dịch vụ của người khác. Nếu đổi cổng API, đổi cả WIFI_AI_API_BASE_URL ở B và $url ở C, rồi restart. Dashboard trống: kiểm GET /events, bộ lọc, DB của A và nguồn hiển thị. HTTP 200 của health không chứng minh có dữ liệu.
- SQLite bị khóa: đóng ứng dụng đang giữ file, kiểm quyền thư mục và dùng một API local. Không xóa DB thật để sửa lỗi. Khi sao lưu, dừng các tiến trình ghi trước và bảo vệ cả file phụ SQLite.
- Chỉ bind loopback. Bearer experimental không bảo vệ /events, summary hoặc Streamlit. Không mở ra mạng, không dùng dữ liệu thật. DB có thể chứa CSV khi replay chưa hoàn tất. Không commit DB, CSV, artifact, token hoặc venv.
- Sau demo, dừng A và B bằng Ctrl+C. Tại A, kiểm tra đúng thư mục tạm trước khi xác nhận xóa. Không áp dụng cho DB mặc định hoặc dữ liệu cần giữ. Đóng C sau khi kiểm tra.

```powershell
$target = (Resolve-Path -LiteralPath $demo -ErrorAction Stop).Path
$tempRoot = (Resolve-Path -LiteralPath $env:TEMP).Path.TrimEnd('\')
if ((Split-Path $target -Parent) -ne $tempRoot -or
    (Split-Path $target -Leaf) -notmatch '^wifi-doc02-[a-f0-9]{32}$' -or
    ((Get-Item -LiteralPath $target).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Unexpected demo directory'
}
Get-ChildItem -LiteralPath $target -Force
Remove-Item -LiteralPath $target -Recurse -Confirm
Remove-Item Env:WIFI_AI_SQLITE_PATH -ErrorAction SilentlyContinue
git status --short
```

## 7. Checklist G5 trên máy sạch — chưa thực hiện

- [ ] Ghi SHA release candidate, OS, kiến trúc, người chạy, phiên bản Python và nguồn installer đã xác minh.
- [ ] Tạo mới hai venv độc lập, ghi dependency versions, pip check và số test pass/fail/skip/warnings. Không dựa vào package global.
- [ ] Xác minh API và Streamlit ở hai terminal, DB mới rỗng, event mẫu, bộ lọc, chi tiết, summary, alternate MOCK và persisted, lỗi khi tắt API và persistence sau restart.
- [ ] Chạy demo synthetic 16 cột với token mới, đối chiếu ID trên ba trang, retry và không có duplicate. Không dùng TestClient thay cho bằng chứng trình duyệt.
- [ ] Kiểm tra cleanup trên Windows, Git status và log đã che dữ liệu. Ghi vấn đề còn mở và giới hạn. Gửi kết quả cho cả ba owner theo [ma trận dự án](../PARALLEL_WORK_MATRIX.md). Không tự cấp gate từ kết quả demo.
