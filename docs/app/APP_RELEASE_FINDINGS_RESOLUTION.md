# APP-RELEASE-02 — Xử lý kết quả diễn tập

Windows x64 · branch `fix/app-release-rehearsal-findings` · Official inference **DISABLED** · G2/G3/G4 **BLOCKED** · G5 **NOT APPROVED**.

## Phạm vi bằng chứng PR #34

- **Lịch sử APP-RELEASE-02 (14/12/2026):** baseline `d85bca83fb4c1b538c8fe107f805ae0c0f386406` kèm thay đổi chưa commit. Các lần tái hiện Dashboard, kiểm tra port và cài venv mới bên dưới thuộc lượt lịch sử.
- **PR HEAD được review và thực sự chạy lại:** `0f22411bd89f5ba148dba5dc9b9b9019ae75dbcd`. Kiểm tra HEAD và working tree trước và sau regression, trước khi sửa báo cáo.
- **Commit sửa tài liệu theo review:** chưa tạo trong lượt xác minh này. Khi HEAD đổi, chạy lại ba nhóm và pip check trên checkout sạch của SHA mới. Ghi SHA và kết quả thực tế vào bình luận PR #34 để tránh thay đổi HEAD chỉ vì cập nhật bằng chứng. Không chuyển kết quả giữa các SHA.

## Kết luận từng finding

- **P1 phân nhóm — FIXED.** Sau merge, lệnh cũ của DOC-02 vẫn chạy E2E replay trong APP-only. APP-RELEASE-01 ghi 415 đạt và 2 lỗi thiếu sklearn. [DOC-02](DOC_02_APP_GUIDE.md) chuyển cả runtime và replay Dashboard sang nhóm XGBoost. Tổng hai nhóm bao phủ toàn bộ tests/api và tests/app, không thêm skip/xfail.
- **Trạng thái tài liệu — FIXED.** Git history develop xác nhận PR #30 tại 99d0aab. [README](../../README.md) và DOC-02 trỏ tới [demo đã merge](APP_LOCAL_DEMO_GUIDE.md).
- **Launcher — đã xử lý trong hướng dẫn.** Trong sandbox, py -0p báo No installed Pythons found và LOCALAPPDATA trỏ sang thư mục sandbox. Ngoài sandbox, cùng lệnh liệt kê 3.11, 3.12 và 3.13 mặc định. File Python311 chạy được cả hai nơi. Đây là khác biệt môi trường, chưa có bằng chứng cài Python hỏng. Chọn đường dẫn tuyệt đối và kiểm patch/x64 trước khi tạo venv.
- **Dashboard — đã cô lập phụ thuộc HTTP. Nguyên nhân lịch sử UNRESOLVED.** Báo cáo APP-RELEASE-01 trên branch feature/app-release-rehearsal chỉ giữ tên test_dashboard_startup và vị trí app.run(), không có trace đầy đủ để xác nhận tên thứ hai. Hai lỗi tái hiện dưới đây là bằng chứng mới.
- **Port — PASS khi shutdown có kiểm soát.** Hai vòng Uvicorn Server.run trong thread với create_app, SQLite tạm và cùng 127.0.0.1:50291. Mỗi vòng GET /events trả 200, đặt should_exit, join(5), thread đã dừng, socket mới bind ngay thành công. Thư mục DB tạm được dọn. Không đổi tùy chọn socket. WinError 10048 lịch sử sau terminate chưa tái hiện. Chưa kiểm lại Streamlit sau forced termination. Khi gặp lại, ghi PID, listener và thời điểm process exit trước khi thử bind lại.

## Dashboard và cách tái hiện

[Hai test](../../tests/app/test_dashboard.py) tạo AppTest riêng, mặc định chọn dữ liệu lưu. [Overview](../../src/app/main.py) đọc summary rồi events qua httpx.get với [timeout 5 giây](../../src/app/api_config.py) mỗi lần. Hai lần chờ đọc có thể dùng hết 10 giây của AppTest trước khi render xong. Không cần SQLite, lỗi import hay state từ test trước để tái hiện.

Trước sửa, chạy trong hai tiến trình pytest độc lập (.venv-xgb có sẵn rồi APP mới). Listener loopback mở cổng tự chọn, không gửi phản hồi. Cả hai lượt đều có kết nối chờ, đều 2 failed (23,22 và 22,48 giây). Trace rút gọn của lần tái hiện trong APP mới:

```text
tests/app/test_dashboard.py::test_dashboard_startup     -> app.run()
tests/app/test_dashboard.py::test_dashboard_navigation  -> app.run()
RuntimeError: AppTest script run timed out after 10(s)
```

Chạy trong terminal riêng với $app đã chọn. Dùng checkout trước sửa để tái hiện lỗi, dùng checkout hiện tại để kiểm cô lập.

```powershell
$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$listener.Start()
try {
    $env:WIFI_AI_API_BASE_URL = "http://127.0.0.1:$($listener.LocalEndpoint.Port)"
    & $app -m pytest tests/app/test_dashboard.py -q --tb=short -p no:cacheprovider
    $listener.Pending()
} finally {
    $listener.Stop()
    Remove-Item Env:WIFI_AI_API_BASE_URL -ErrorAction SilentlyContinue
}
```

Sau sửa, fixture theo từng test dùng FastAPI TestClient trong context, SQLite riêng dưới tmp_path, monkeypatch URL và httpx.get tự hoàn nguyên. Không thay timeout hoặc assertion. Ba lượt đều 2 passed, Pending=False (1,66 / 1,84 / 1,78 giây). Đảo thứ tự sau persisted Dashboard, trước metrics với URL trỏ cổng đã đóng cũng đạt 25 tests. Không thấy phụ thuộc thứ tự trong mẫu này. Chưa chứng minh lỗi production. Nếu tái diễn, giữ log pytest -vv --tb=long --durations=20, thứ tự, tình trạng API, tải máy và phiên bản package, loại bỏ bí mật trước khi chia sẻ.

## Lệnh và kết quả lịch sử (d85bca83 cùng thay đổi chưa commit)

Chạy từ gốc repo. Hai môi trường mới dưới TEMP của Windows ngoài sandbox. Ví dụ tái lập dùng tên mới mỗi lần. Không cần activate.

Ví dụ đã cập nhật sau review dùng đường dẫn cài theo tài khoản Windows dưới `LOCALAPPDATA`. Đã kiểm tra riêng bước chọn interpreter trên Windows. Nếu cài ở nơi khác hoặc sandbox chuyển hướng thư mục này, thay dòng gán `$base` bằng đường dẫn tuyệt đối đã xác minh và giữ kiểm tra phiên bản.

```powershell
$base = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
if (-not (Test-Path -LiteralPath $base -PathType Leaf)) {
    throw "Python 3.11 installation not found at $base"
}
& $base -V
& $base -c "import sys; sys.exit(0 if sys.version_info[:3] == (3,11,9) and sys.maxsize > 2**32 else 1)"
if ($LASTEXITCODE) { throw 'Expected Python 3.11.9 x64' }
$root = Join-Path $env:TEMP ("wifi-rel02-" + [guid]::NewGuid())
foreach ($name in 'app','xgb') {
    & $base -m venv "$root\$name"
    if ($LASTEXITCODE) { throw 'venv failed' }
    $python = "$root\$name\Scripts\python.exe"
    $packages = @('-r','requirements-app.txt')
    if ($name -eq 'xgb') { $packages += @('-r','requirements-ai-xgboost.txt') }
    & $python -m pip install -q --only-binary=:all: @packages
    if ($LASTEXITCODE) { throw 'pip failed' }
    & $python -m pip check
    & $python -m pip --version
    & $python -c "import sys; print(sys.executable,sys.prefix,sys.base_prefix); sys.exit(sys.prefix == sys.base_prefix)"
}
$app = "$root\app\Scripts\python.exe"
$xgb = "$root\xgb\Scripts\python.exe"
& $app -m pytest tests/app/test_persisted_dashboard.py tests/app/test_dashboard.py::test_dashboard_navigation tests/app/test_dashboard.py::test_dashboard_startup tests/app/test_dashboard_metrics.py -q --tb=short
& $app -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py --ignore=tests/app/test_replay_dashboard_e2e.py -q --tb=short
& $xgb -m pytest tests/api/test_replay_runtime.py tests/app/test_replay_dashboard_e2e.py -q --tb=short
& $xgb -m pytest tests -q --tb=short -rs
```

CPython 3.11.9, pip 24.0 trong từng venv, prefix khác base_prefix, pip check PASS cả hai. APP không tìm thấy sklearn hoặc xgboost qua find_spec.

| Lượt sau sửa | Pass | Fail | Skip | Warning |
|---|---:|---:|---:|---:|
| APP-only | 415 | 0 | 0 | 2 |
| Hai module XGBoost | 14 | 0 | 0 | 2 |
| Full trong XGBoost | 683 | 0 | 3 | 2 |

Ba skip DATA cần WIFI_ZENODO_ROOT. Hai cảnh báo deprecation FastAPI/OpenTelemetry và Starlette/httpx. Không cộng các lượt có test trùng. Chưa diễn tập trên máy sạch độc lập hoặc chạy lại demo trình duyệt ở lượt này.

## Xác minh lại trên commit 0f22411 (14/12/2026)

Chạy từ gốc repo. Cả hai lần `git status --porcelain` đều không có đầu ra. HEAD trước và sau trùng SHA đầy đủ của PR ở đầu báo cáo. Tái sử dụng hai venv độc lập, CPython 3.11.9 x64, prefix riêng, user site và system site-packages đều tắt. APP dùng pip 26.3.1, không có sklearn/xgboost. Venv tích hợp dùng pip 24.0, có cả hai package. Hai lệnh pip check đều trả 0, không có dependency hỏng.

```powershell
git status --porcelain
git rev-parse HEAD
$app = '.\.venv\Scripts\python.exe'
$xgb = '.\.venv-xgb\Scripts\python.exe'
foreach ($py in $app,$xgb) {
    & $py -c "import sys,site; print(sys.version,sys.prefix,sys.base_prefix,site.ENABLE_USER_SITE); assert sys.prefix != sys.base_prefix and sys.version_info[:3] == (3,11,9)"
    & $py -m pip --version
    & $py -m pip check
    "pip check exit $LASTEXITCODE"
}
& $app -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py --ignore=tests/app/test_replay_dashboard_e2e.py -q --tb=short
"APP exit $LASTEXITCODE"
& $xgb -m pytest tests/api/test_replay_runtime.py tests/app/test_replay_dashboard_e2e.py -q --tb=short
"XGB exit $LASTEXITCODE"
& $xgb -m pytest tests -q --tb=short -rs
"Full exit $LASTEXITCODE"
git rev-parse HEAD
git status --porcelain
```

| Lượt chạy trên commit | Pass | Fail | Skip | Warning | Giây |
|---|---:|---:|---:|---:|---:|
| APP-only | 415 | 0 | 0 | 2 | 20,11 |
| Hai module XGBoost | 14 | 0 | 0 | 2 | 16,25 |
| Full trong XGBoost | 683 | 0 | 3 | 2 | 45,01 |

Cả ba lệnh pytest trả 0. Mỗi lượt có hai cảnh báo deprecation: FastAPI telemetry dùng `opentelemetry._logs` và Starlette TestClient dùng `httpx`. Full bỏ qua ba ca cần `WIFI_ZENODO_ROOT` cho PKL thật tại `tests/data/test_data08_audit.py:161`, `tests/data/test_preprocessing_real_pkl.py:19` và `tests/data/test_splitter.py:193`. Chưa kiểm dữ liệu thật, cài đặt trên máy sạch, browser demo hoặc shutdown trong lượt xác minh PR này. Nguyên nhân Dashboard lịch sử vẫn **UNRESOLVED**.
