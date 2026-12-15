# APP-RELEASE-01 — Diễn tập phát hành tích hợp

**Kết luận ngày 14/12/2026: PASS cho demo synthetic trên venv mới, chưa đủ điều kiện nghiệm thu G5.** Cần sửa hướng dẫn tách test sau merge, theo dõi độ ổn định của test Dashboard và diễn tập lại trên máy độc lập. G2/G3/G4 **BLOCKED**. Official inference **DISABLED**.

## 1. Baseline và phạm vi

- Branch `feature/app-release-rehearsal`. HEAD, develop local và refs/heads/develop trên origin cùng SHA **d85bca83fb4c1b538c8fe107f805ae0c0f386406**. Working tree sạch trước chạy.
- Thứ tự merge trên develop theo first-parent: #27 9cc2edc, #28 3382774, #30 99d0aab, #31 0c52d8a, #32 9722d0f, #29 d85bca8.
- Đối chiếu [README](../../README.md), [DOC-02](DOC_02_APP_GUIDE.md), [demo local](APP_LOCAL_DEMO_GUIDE.md), [QA-02](QA_02_APP_VERIFICATION.md) và [replay contract](APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md). Không sửa source, schema, runtime hay tài liệu gốc. Chỉ dùng XGBoost EXPERIMENTAL và fixture synthetic.

```powershell
git status -sb
git rev-parse HEAD develop
git ls-remote origin refs/heads/develop
git log -7 --oneline --first-parent
Get-FileHash requirements*.txt
```

## 2. Cài đặt và môi trường

Windows x64 build 26300, PowerShell 7, CPython 3.11.9 AMD64 đã có trên máy. Tạo **hai venv mới** trong TEMP, mỗi venv có include-system-site-packages=false. Không dùng .venv hoặc .venv-xgb của checkout. Dưới đây gộp hai lần tạo riêng thành một khối, thay đường dẫn tài khoản bằng biến và giữ mỗi interpreter trong biến riêng. Chạy từ gốc repository.

```powershell
$base = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
& $base -c "import sys; print(sys.executable,sys.version); assert sys.version_info[:3]==(3,11,9) and sys.maxsize>2**32"
if ($LASTEXITCODE -ne 0) { throw 'Python 3.11.9 x64 required' }
$dir = Join-Path $env:TEMP ('wifi-release-' + [guid]::NewGuid().ToString('N'))
$appDir = Join-Path $env:TEMP ('wifi-release-app-' + [guid]::NewGuid().ToString('N'))
& $base -m venv $dir
if ($LASTEXITCODE -ne 0) { throw 'XGB venv' }
$py = Join-Path $dir 'Scripts\python.exe'
& $py -m pip install --only-binary=:all: -r requirements-app.txt -r requirements-ai-xgboost.txt --disable-pip-version-check --quiet
if ($LASTEXITCODE -ne 0) { throw 'XGB dependencies' }
& $py -m pip check
& $base -m venv $appDir
if ($LASTEXITCODE -ne 0) { throw 'APP venv' }
$appPy = Join-Path $appDir 'Scripts\python.exe'
& $appPy -m pip install --only-binary=:all: -r requirements-app.txt --disable-pip-version-check --quiet
if ($LASTEXITCODE -ne 0) { throw 'APP dependencies' }
& $appPy -m pip check
```

Cả hai lần cài ngoài sandbox trả exit 0 và pip check báo No broken requirements found. Trong sandbox, py -3.11 ban đầu báo No installed Python found và pip trên venv tạm đầu tiên không tìm thấy fastapi==0.165.0. Dùng executable trực tiếp theo DOC-02 và tạo venv mới trong TEMP của người dùng ngoài sandbox đã giải quyết. Không đổi pin. Không kết luận lỗi package từ lần thử sandbox.

| Đầu vào | SHA-256 byte tại checkout |
|---|---|
| [requirements-app.txt](../../requirements-app.txt) | `7184cada022707b75c2b6ff595509f2a34a4d58b4c63e37ae791729bda9c3a07` |
| [requirements-ai-xgboost.txt](../../requirements-ai-xgboost.txt) | `b0210dd3cbdfa52de899faa027a4e8294c057a5bb8bdda3c99b7c6041a177198` |

Venv tích hợp dùng pip 24.0, FastAPI 0.165.0, Starlette 1.10.0, Uvicorn 0.54.0, httpx 0.28.1, Streamlit 1.67.0, Plotly 7.1.0, pandas 3.1.1, pytest 9.2.0, NumPy 2.4.6, SciPy 1.16.3, scikit-learn 1.7.2, joblib 1.5.3, threadpoolctl 3.6.0 và XGBoost 3.1.3. Không tìm thấy torch hoặc skops. Venv APP có Streamlit, không có sklearn hoặc xgboost.

## 3. Demo qua localhost

Tái lập theo mục 1–8 của [APP_LOCAL_DEMO_GUIDE.md](APP_LOCAL_DEMO_GUIDE.md) với $py trỏ tới venv tích hợp mới ở cả ba terminal. Không chạy lại phần tạo venv trong guide. Các lệnh chính và biến tương đương:

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:WIFI_AI_RUNTIME_PROFILE = 'xgboost'
$env:NO_PROXY = '127.0.0.1,localhost'
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:18761'
# A: generate fixture once (guide section 2), define and start section 3
Start-WifiDemoApi
# B: separate terminal
& $py -m streamlit run src/app/main.py --server.address=127.0.0.1 --server.port=18762 --server.headless=true --browser.gatherUsageStats=false
# C: after defining the function in section 5
Invoke-WifiDemoCheck send
# Inspect browser. Stop and restart only A, keeping the same DEMO_DIR and token.
# C:
Invoke-WifiDemoCheck verify
```

**Cách chạy thực tế.** Trình điều phối tạm đọc trực tiếp ba here-string Python của guide theo thứ tự generator, server, client. Mỗi đoạn chạy bằng stdin của interpreter mới (`& $py -`). Thay thao tác Read-Host bằng token ngẫu nhiên 48 ký tự hex trong môi trường riêng API/client, không truyền sang UI. Dùng DEMO_DIR trong TemporaryDirectory, DEMO_STEP=send rồi verify. Không chép token, artifact hay DB vào Git. Lần kiểm shutdown có bổ sung bộ phát SIGINT trong tiến trình thử nghiệm và dùng runpy chạy entry point Streamlit với cùng tham số. Không chỉnh code ứng dụng.

- Generator tạo model, manifest, mapping và state synthetic. Kiểm CSV có đúng một header và ba hàng, mỗi dòng 16 cột feature_00…feature_15. Hàng 0 và 2 giống nhau. Không dùng form hai cột của CSV Offline.
- Hai tiến trình thật dùng loopback. Lượt xác nhận cuối có Uvicorn PID 6372 rồi 22472, Streamlit launcher PID 45904 giữ nguyên. Kiểm GET /health và /_stcore/health. Client httpx gửi POST /experimental/replays với bearer, CSV, manifest và Idempotency-Key, nhận 201. POST batches (0,1) rồi (1,2) trả 200, RUNNING 1 → COMPLETED 3.
- GET trạng thái, /events, /events?alert=true và /dashboard/event-summary khớp. Client kiểm model, label theo reference trước export, source synthetic_local_demo, row_index, mode experimental. SELECT chỉ đọc ở events.db cho COUNT(*)=3, SUM(alert)=2 và ba mapping đúng thứ tự.
- Playwright có sẵn trên máy điều khiển **Chrome headless 159.0.8154.59** tại http://127.0.0.1:18762. Đọc event_id trong bảng Streamlit và bốn KPI, chuyển trang qua sidebar. Không dùng TestClient hoặc AppTest làm bằng chứng trình duyệt.

| Kiểm tra | Trước restart | Sau restart API |
|---|---|---|
| Tổng quan — Tổng / alert / non-alert / tỷ lệ | 3 / 2 / 1 / 66.7% | 3 / 2 / 1 / 66.7% |
| Bảng gần đây | /0, /1, /2 | /0, /1, /2 |
| Detection History | /0, /1, /2 | /0, /1, /2 |
| Alert Management | /0, /2 | /0, /2 |

Tiền tố ID là `replay/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`. Hàng /0 và /2 là Synthetic class 5, alert=true. /1 là Synthetic class 9, alert=false. Đây là rule demo, không phải thống kê hiệu năng. Lượt cuối giữ timestamp UTC 2026-12-14T11:40:30.761291Z cho /0 và 2026-12-14T11:40:30.790278Z cho /1 và /2. Sau restart không upload lại. Client so toàn bộ ba event với snapshot trước restart, retry batch (1,2) cả hai lượt trả đúng events cũ, không tăng số bản ghi.

**Shutdown.** Lượt đầu đã đạt HTTP và browser nhưng thử bind lại ngay sau terminate báo WinError 10048. Kiểm lại không có listener, sau đó bind được cả hai cổng. Chưa kết luận nguyên nhân. Lượt hai gửi SIGINT thay cho terminate. Cả hai Uvicorn ghi Application shutdown complete, launcher API và UI thoát mã 0, xóa được thư mục fixture gồm SQLite, kết nối lại bị từ chối (10061) ở cả hai cổng.

## 4. Regression trên venv mới

Đã dùng các lệnh sau, với tên biến môi trường như mục 2. Tách bước kiểm tra riêng khỏi full suite, không cộng dồn kết quả.

```powershell
& $py -m pytest tests/app/test_replay_dashboard_e2e.py -q --tb=short -p no:cacheprovider
& $py -m pytest tests -q -rs --tb=short -p no:cacheprovider
# Rerun without overriding the UI API origin or disabling bytecode
Remove-Item Env:WIFI_AI_API_BASE_URL, Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue
& $py -m pytest tests/app/test_dashboard.py -q --tb=short -p no:cacheprovider
& $py -m pytest tests -q -rsf --tb=short -p no:cacheprovider
# DOC-02 section 5, reproduces the APP-only dependency mismatch
& $appPy -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py -q --tb=short -p no:cacheprovider
# Verified split after PR 29
& $appPy -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py --ignore=tests/app/test_replay_dashboard_e2e.py -q --tb=short -p no:cacheprovider
& $py -m pytest tests/api/test_replay_runtime.py tests/app/test_replay_dashboard_e2e.py -q --tb=short -p no:cacheprovider
```

| Lượt | Pass | Fail | Skip | Warnings | Giây |
|---|---:|---:|---:|---:|---:|
| Synthetic E2E raw và prepared | 2 | 0 | 0 | 2 | 9,57 |
| Full lần đầu, môi trường demo, có chạy tác vụ song song | 681 | 2 | 3 | 2 | 58,37 |
| Dashboard chạy riêng | 2 | 0 | 0 | 0 | 18,84 |
| Full chạy lại | 683 | 0 | 3 | 2 | 55,81 |
| APP-only theo danh sách DOC-02 | 415 | 2 | 0 | 2 | 31,50 |
| APP-only loại cả hai module cần AI | 415 | 0 | 0 | 2 | 31,88 |
| Hai module trên venv XGBoost | 14 | 0 | 0 | 2 | 6,82 |

- Lần đầu có hai lỗi tại nhóm Dashboard, trace còn lưu cho thấy test_dashboard_startup dừng tại AppTest.run(). Log bị rút gọn, không đủ xác định ngoại lệ cuối hay nguyên nhân cả hai lỗi. Chạy riêng [test_dashboard.py](../../tests/app/test_dashboard.py) và chạy lại full đạt mà không sửa code. Kết quả cuối khớp baseline nhưng cần kiểm tra tính ổn định trên CI với API URL và tải máy được kiểm soát.
- Ba skip thuộc DATA do thiếu WIFI_ZENODO_ROOT ở test_data08_audit.py:161, test_preprocessing_real_pkl.py:19 và test_splitter.py:193. Không dùng PKL thật. Cảnh báo lặp lại từ FastAPI/OpenTelemetry (opentelemetry._logs) và Starlette/TestClient (httpx). Bộ AI isolated unittest dùng baseline ngoài không nằm trong pytest và chưa chạy lại ở lượt này.

## 5. Sai lệch, việc còn mở và quyết định

| Ưu tiên | Phát hiện | Đề xuất trước G5 |
|---|---|---|
| P1 | README dòng 59 và DOC-02 dòng 138, 188 vẫn ghi PR #30 pending hoặc cần kiểm tra lại. File đã merge tại 99d0aab. | APP cập nhật link trực tiếp và trạng thái trong PR tài liệu riêng. |
| P1 | DOC-02 dòng 152–157 chỉ loại test_replay_runtime.py khỏi APP-only. Sau #29, [test_replay_dashboard_e2e.py](../../tests/app/test_replay_dashboard_e2e.py) cũng import fixture AI cần sklearn và XGBoost. Cả raw và prepared báo ModuleNotFoundError: sklearn dù pip check đạt. | Dùng cách chia 415 + 14 ở mục 4 hoặc chạy toàn suite trong môi trường tích hợp. Không bỏ hẳn hai ca E2E. |
| P1 | Full regression chưa ổn định qua hai lượt. Hướng dẫn dùng py -3.11 phụ thuộc launcher nhận đúng interpreter. | Lưu log đầy đủ nếu tái hiện. Dẫn tới cách chọn executable của DOC-02. |
| P2 | Bind lại tức thời từng lỗi dù dịch vụ đã kết thúc. | Chờ tiến trình thoát, kiểm listener và thử lại trước khi kết luận rò handle. |

**Giới hạn máy sạch.** Chỉ cô lập site-packages. Dùng lại Windows, tài khoản, Python gốc, cấu hình pip và cache có thể tồn tại, Git checkout, Node/Playwright và Chrome có sẵn. Chưa kiểm cài CPython từ installer, máy độc lập, nhập prompt tương tác, cấu hình proxy khác hoặc lệnh cleanup thủ công. Không khẳng định tái lập toàn bộ dependency bắc cầu từ file khóa. Hai venv tạm được xóa sau khi kiểm tra đúng đường dẫn và không có reparse point, Test-Path trả False cho cả hai. Không giữ token, CSV, DB hay model trong repo.

**Quyết định nghiệm thu.** Chấp nhận bằng chứng vận hành synthetic qua hai tiến trình, trình duyệt, SQLite, restart và retry. Chưa chấp nhận hướng dẫn APP-only nguyên trạng cho người dùng mới. Cần xử lý P1, diễn tập độc lập và chốt bằng chứng QA/release với ba owner theo [ma trận dự án](../PARALLEL_WORK_MATRIX.md). DATA/AI vẫn cần lineage, split, state TRAIN_ONLY, lựa chọn và đánh giá model, loader cùng phê duyệt riêng. Không dùng kết quả này thay gate chính thức.
