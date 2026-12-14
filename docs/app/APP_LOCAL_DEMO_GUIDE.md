# APP-DEMO-01 — Demo CSV synthetic qua Uvicorn và Streamlit

**Chỉ chạy local · XGBoost SYNTHETIC / EXPERIMENTAL · G2/G3/G4 BLOCKED · Official inference DISABLED.**

Mục tiêu là theo dõi cùng ba event từ CSV đến SQLite và trình duyệt qua hai tiến trình, rồi kiểm tra lại sau khi restart API. Không dùng dữ liệu cá nhân, AWID3, model chính thức hoặc kết quả demo làm số liệu đánh giá. [CSV Offline](../../src/app/csv_replay_view.py) chỉ kiểm hai cột demo_count và demo_signal. Demo này gửi CSV raw **16 cột** bằng HTTP client, không dùng nút upload đó.

## 1. Chuẩn bị trên Windows

Mở ba terminal PowerShell 7 độc lập, cùng tài khoản, tại thư mục chứa src và tests. A chạy Uvicorn, B chạy Streamlit, C chỉ gửi request và kiểm kết quả rồi thoát Python. Dùng cổng trống 18761 và 18762. Không công khai qua LAN hoặc tunnel. Bearer chỉ bảo vệ route experimental, không bảo vệ toàn bộ API.

Nếu đã có .venv-xgb riêng chứa cả APP và AI, bỏ qua bước tạo môi trường. Nếu chưa có, chạy một lần tại A. Tạo venv ngoài repo vì quy tắc ignore .venv-xgb có thể chỉ tồn tại trên máy người phát triển.

```powershell
$venv = Join-Path $env:LOCALAPPDATA 'WifiAiDemo\venv-xgb'
if (Test-Path -LiteralPath $venv) { throw 'Use a fresh environment' }
$base = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
if (!(Test-Path -LiteralPath $base -PathType Leaf)) { throw 'Set $base to the verified interpreter' }
& $base -c "import sys; print(sys.executable,sys.version); sys.exit(0 if sys.version_info[:3]==(3,11,9) and sys.maxsize>2**32 else 1)"
if ($LASTEXITCODE -ne 0) { throw 'Need CPython 3.11.9 x64' }
& $base -m venv $venv
if ($LASTEXITCODE -ne 0) { throw 'Cannot create venv' }
& (Join-Path $venv 'Scripts\python.exe') -m pip install --only-binary=:all: -r requirements-app.txt -r requirements-ai-xgboost.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
```

Chạy khối chung **ở cả A, B và C**. Không dùng Python -O vì client dùng assertion. Nếu dùng .venv-xgb đã có tại gốc repo, thay dòng đầu bằng `$py = (Resolve-Path .\.venv-xgb\Scripts\python.exe).Path` ở cả ba terminal.

```powershell
$py = Join-Path $env:LOCALAPPDATA 'WifiAiDemo\venv-xgb\Scripts\python.exe'
$env:PYTHONUTF8 = '1'
$env:WIFI_AI_RUNTIME_PROFILE = 'xgboost'
$env:NO_PROXY = '127.0.0.1,localhost'
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:18761'
& $py -c "import sys; print(sys.executable,sys.version,sys.prefix,sys.base_prefix); assert sys.version_info[:3] == (3,11,9) and sys.maxsize > 2**32 and sys.prefix != sys.base_prefix and __debug__; import fastapi, uvicorn, streamlit, httpx, xgboost"
if ($LASTEXITCODE -ne 0) { throw 'Check interpreter and packages' }
& $py -m pip --version
& $py -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Check dependencies' }
```

Dùng trình quản lý mật khẩu tạo một token ngẫu nhiên dùng một lần gồm 48 ký tự chữ và số ASCII. Chỉ A và C nhập cùng giá trị qua prompt ẩn ở các bước sau. Không đặt token vào lệnh, URL, file, ảnh chụp hay Streamlit. Tránh ghi transcript. Dùng tài khoản và thư mục tạm riêng tư. Đảm bảo hai cổng chưa có dịch vụ khác trước khi gửi bearer.

## 2. A — tạo fixture đúng một lần

Dùng [generator của AI](../../tests/models/fixtures/app12_model_artifact.py) từ checkout đã review theo [handoff](../ai/AI_APP12_RUNTIME_HANDOFF.md). Generator fit fixture nhỏ với seed cố định, sinh model, mapping, state, manifest và probe ngoài Git. Chọn hai nhãn khác nhau theo dự đoán tham chiếu trước export, lặp hàng đầu để kiểm tra duplicate. Chỉ nhãn đầu kích hoạt rule thử nghiệm. Không gán nghĩa tấn công cho nhãn này.

```powershell
$env:DEMO_DIR = Join-Path $env:TEMP ("wifi-app-demo-" + [guid]::NewGuid().ToString('N'))
@'
import csv, json, os, runpy
from pathlib import Path

root = Path(os.environ["DEMO_DIR"])
root.mkdir(exist_ok=False)
build = runpy.run_path("tests/models/fixtures/app12_model_artifact.py")["build_fixture"]
artifact, manifest, mapping, state, raw, reference = build(root, family="xgboost")
meta = json.loads(manifest.read_bytes())
names = [f"feature_{i:02d}" for i in range(16)]
assert meta["feature_order"] == names and meta["feature_dtype"] == "float64"
label = reference[0]["predicted_label"]
other = next(i for i, r in enumerate(reference) if r["predicted_label"] != label)
order = [0, other, 0]
with (root / "demo.csv").open("x", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(names)
    writer.writerows(raw[order].tolist())
keys = ("feature_schema_version", "feature_mapping_version", "feature_mapping_sha256",
        "preprocessing_format_version", "preprocessing_version", "preprocessing_state_sha256",
        "fit_scope", "model_name", "model_version", "model_artifact_sha256")
declared = {k: meta[k] for k in keys}
declared.update(input_source="synthetic_local_demo", input_mode="raw",
                feature_columns=[dict(name=n, dtype="float64") for n in names],
                training_source_declared="synthetic")
(root / "request.json").write_text(json.dumps(declared), encoding="utf-8")
(root / "expected.json").write_text(json.dumps([reference[i] for i in order]), encoding="utf-8")
print("Synthetic fixture ready:", root)
'@ | & $py -
if ($LASTEXITCODE -ne 0) { throw 'Fixture failed' }
```

Giữ A mở. Chỉ sao chép **đường dẫn** in sau Synthetic fixture ready cho C. Không sửa hoặc thay file. request.json chỉ là khai báo client. Phía server dùng manifest.json từ bộ fixture cục bộ và [loader AI](../ai/AI_MODEL_ARTIFACT_LOADER.md) kiểm byte export, fingerprint model, mapping và state. Cùng generator tạo manifest và artifact chỉ phù hợp demo cô lập. Không có bằng chứng publisher độc lập cho triển khai thật. Không tải model bên ngoài vào thư mục này.

## 3. A — chạy FastAPI có replay runtime

[create_app](../../src/api/main.py) mặc định không gắn predictor. Chạy riêng uvicorn src.api.main:app không đủ cho demo. Khối sau truyền [ReplayRuntimeConfig](../../src/api/replay_runtime.py), bốn Path, AlertPolicy và đường dẫn SQLite tường minh. Không bật POST /experimental/inference. Dùng một worker, không reload.

```powershell
$server = @'
import json, os, uvicorn
from pathlib import Path
from src.api.main import create_app
from src.api.replay_runtime import ReplayRuntimeConfig
from src.alerts.rules import AlertPolicy, LabelRule

root = Path(os.environ["DEMO_DIR"])
manifest = root / "manifest.json"
meta = json.loads(manifest.read_bytes())
assert meta["model_family"] == "xgboost" and meta["training_source"] == "synthetic"
assert meta["execution_mode"] == meta["fit_scope"] == "EXPERIMENTAL"
flag = json.loads((root / "expected.json").read_bytes())[0]["predicted_label"]
policy = AlertPolicy(
    model_name=meta["model_name"], model_version=meta["model_version"],
    known_labels=meta["class_order"], confidence_calibrated=False, anomaly_rule=None,
    label_rules=(LabelRule(label=flag, severity="demo-alert", min_confidence=None),),
)
config = ReplayRuntimeConfig(root / "xgboost.model", manifest, root / "mapping.json",
                             root / "state.json", policy)
app = create_app(root / "events.db", experimental_replay_runtime=config,
                 experimental_inference_token=os.environ.pop("DEMO_TOKEN"))
uvicorn.run(app, host="127.0.0.1", port=18761, access_log=False)
'@
function Start-WifiDemoApi {
    $env:DEMO_TOKEN = Read-Host 'Demo token' -MaskInput
    try { $server | & $py - }
    finally { Remove-Item Env:DEMO_TOKEN -ErrorAction SilentlyContinue }
}
Start-WifiDemoApi
```

Chờ Application startup complete và xác nhận API bind đúng 127.0.0.1:18761. Health OK chưa chứng minh runtime nạp thành công. POST tạo replay ở bước 5 mới kiểm được đường này.

## 4. B — chạy Streamlit độc lập

[API config](../../src/app/api_config.py) đọc WIFI_AI_API_BASE_URL và dùng timeout 5 giây. Chạy sau khối chung ở bước 1.

```powershell
& $py -m streamlit run src/app/main.py --server.address=127.0.0.1 --server.port=18762 --server.headless=true --browser.gatherUsageStats=false
```

Chờ Streamlit sẵn sàng. Mở trình duyệt sau khi gửi CSV hoặc reload trang nếu đã mở từ trước.

## 5. C — gửi CSV, chạy hai batch và kiểm tra SQLite

Sau khối chung, nhập đường dẫn của A không kèm dấu nháy. Dùng DB mới cho mỗi lần demo. Key cố định gồm 32 chữ a chỉ dùng trong DB tạm này. Không thay key để thử lại khi mất phản hồi.

```powershell
$env:DEMO_DIR = (Resolve-Path -LiteralPath (Read-Host 'Demo directory from A')).Path
Invoke-RestMethod "$env:WIFI_AI_API_BASE_URL/health"
Invoke-RestMethod 'http://127.0.0.1:18762/_stcore/health'
$client = @'
import json, os, sqlite3, httpx
from contextlib import closing
from pathlib import Path

root = Path(os.environ["DEMO_DIR"])
key = "a" * 32
base = "/experimental/replays"
run = base + "/" + key
auth = {"Authorization": "Bearer " + os.environ.pop("DEMO_TOKEN")}
expected = json.loads((root / "expected.json").read_bytes())
def check(response, code=200):
    if response.status_code != code:
        raise RuntimeError(f"{response.request.url.path} HTTP {response.status_code}")
    return response.json()

with httpx.Client(base_url="http://127.0.0.1:18761", trust_env=False, timeout=30) as c:
    assert check(c.get("/health"))["status"] == "ok"
    if os.environ["DEMO_STEP"] == "send":
        assert check(c.get("/events")) == []
        headers = auth | {"Content-Type": "text/csv", "Idempotency-Key": key,
                          "X-Replay-Manifest": (root / "request.json").read_text("utf-8")}
        created = check(c.post(base, headers=headers, content=(root / "demo.csv").read_bytes()), 201)
        assert created["total_rows"] == 3 and created["replay_id"] == key
        for start, size in [(0, 1), (1, 2)]:
            result = check(c.post(run + "/batches", headers=auth,
                                  json={"start_row": start, "row_count": size}))
            print(result["status"], result["committed_rows"])
    status = check(c.get(run, headers=auth))
    assert status["status"] == "COMPLETED" and status["committed_rows"] == 3
    assert status["provenance"]["execution_mode"] == "EXPERIMENTAL"
    events = sorted(check(c.get("/events")), key=lambda e: e["event_id"])
    ids = [f"replay/{key}/{i}" for i in range(3)]
    assert [e["event_id"] for e in events] == ids
    assert [e["alert"] for e in events] == [True, False, True]
    for i, e in enumerate(events):
        assert expected[i].items() <= e.items()
        assert e["source"] == "synthetic_local_demo"
        assert e["details"]["replay"]["row_index"] == i
        assert e["details"]["inference_mode"] == "experimental"
        print(e["event_id"], e["predicted_label"], e["alert"], e["timestamp"])
    alerts = check(c.get("/events", params={"alert": True}))
    assert sorted(e["event_id"] for e in alerts) == ids[::2]
    summary = check(c.get("/dashboard/event-summary"))
    assert (summary["total_events"], summary["total_alerts"],
            summary["non_alert_events"], summary["alert_rate"]) == (3, 2, 1, 2/3)
    snapshot = root / "before-restart.json"
    if os.environ["DEMO_STEP"] == "send":
        snapshot.write_text(json.dumps(events), encoding="utf-8")
    else:
        assert events == json.loads(snapshot.read_bytes())
    retry = check(c.post(run + "/batches", headers=auth, json={"start_row": 1, "row_count": 2}))
    assert retry["events"] == events[1:]
    with closing(sqlite3.connect((root / "events.db").as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("SELECT count(*), sum(alert) FROM detection_events").fetchone() == (3, 2)
        assert db.execute("SELECT row_index,event_id FROM replay_event_rows ORDER BY row_index").fetchall() == list(enumerate(ids))
    print("PASS", os.environ["DEMO_STEP"], "3 events, 2 alerts, retry OK")
'@
function Invoke-WifiDemoCheck {
    param([ValidateSet('send','verify')][string]$Step)
    $env:DEMO_STEP = $Step
    $env:DEMO_TOKEN = Read-Host 'Demo token' -MaskInput
    try {
        $client | & $py -
        if ($LASTEXITCODE -ne 0) { throw 'Demo check failed' }
    } finally {
        Remove-Item Env:DEMO_TOKEN, Env:DEMO_STEP -ErrorAction SilentlyContinue
    }
}
Invoke-WifiDemoCheck send
```

Kỳ vọng RUNNING 1, COMPLETED 3 và PASS send. Client kiểm kết quả so với dự đoán tham chiếu, đọc lại batch cuối theo đúng biên, xác nhận ba mapping và ba event trong events.db ở chế độ chỉ đọc. Giữ nguyên C cho bước 7.

## 6. Đối chiếu bằng trình duyệt

Mở [Streamlit local](http://127.0.0.1:18762), chọn **Dữ liệu đã lưu**. Trong bảng, mở rộng cột event_id hoặc dùng ô chọn chi tiết để so **toàn bộ ID** với log của C. Thứ tự hiển thị theo thời gian có thể khác thứ tự CSV.

| Trang | Kết quả cần thấy |
|---|---|
| Tổng quan | Total Events 3, Total Alerts 2, Non-alert Events 1, Alert Rate 66.7%. Bảng gần đây có đủ /0, /1, /2. |
| Detection History | Bỏ lọc, đủ ba ID cùng tiền tố replay/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/. /0 và /2 có cùng dự đoán nhưng khác ID. /1 có alert=false. |
| Alert Management | Chỉ /0 và /2. Chọn chi tiết để kiểm tra row_index, raw, EXPERIMENTAL và classification.severity bằng demo-alert. |

Nguồn là synthetic_local_demo, model xgboost, hiển thị EXPERIMENTAL (khai báo). Không suy diễn confidence khi chưa calibration. Tỷ lệ 2/3 do chọn fixture và policy, không đánh giá mô hình. Ghi lại SHA repo, ID và timestamp nếu cần biên bản, không lưu bearer.

## 7. Restart và kiểm tra persistence

1. Giữ B và C. Ở A nhấn Ctrl+C, chờ Uvicorn dừng. Không tạo lại fixture, không đổi DEMO_DIR.
2. Tại A chạy lại `Start-WifiDemoApi`, nhập cùng token. Đợi API sẵn sàng.
3. Tại C chạy `Invoke-WifiDemoCheck verify`. Lần này client đọc trạng thái trước, so toàn bộ events với before-restart.json rồi retry đúng batch đã commit. Không upload lại. Cần thấy PASS verify, vẫn 3 events và 2 alerts.
4. Reload trình duyệt và lặp bước 6. Nếu ID, timestamp hoặc số lượng đổi, dừng demo và kiểm tra đường dẫn DB.

## 8. Xử lý lỗi và cleanup

| Triệu chứng | Xử lý |
|---|---|
| Không kết nối, sai cổng hoặc Dashboard rỗng | Kiểm tra cả hai health URL và đúng tiến trình. Kiểm tra biến môi trường ở B trước khi chạy, reload và bỏ lọc. Không chuyển sang MOCK để thay kết quả. |
| 401 hoặc từ chối token lúc startup | Kiểm tra lại token URL-safe, ít nhất 32 ký tự. Không in token ra màn hình. |
| 503 | Kiểm tra factory, profile, policy, bốn file và quyền DB. Không dùng app mặc định hoặc bỏ qua checksum. |
| 413 / 422 | Kiểm tra CSV UTF-8 tối đa 1 MiB, đúng 16 feature_00…feature_15, không có axis_16, header manifest đúng và batch 1–256. |
| 409 hoặc PARTIAL | Theo [contract](APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md), kiểm tra GET trạng thái bằng cùng bearer và replay ID. Khôi phục đúng bundle nếu identity mismatch. Chỉ tiếp tục đúng next_row khi policy cho phép. Không retry mù, không sửa DB. Nếu chưa có snapshot trước restart thì chưa thể xác nhận persistence bằng verify. |
| File bị khóa trên Windows | Dừng API/UI, đóng trình xem SQLite và client. Không ép xóa khi còn tiến trình dùng DB. |

Dừng A và B bằng Ctrl+C. Đóng C. Tại A xác nhận đúng thư mục do bước 2 tạo trước khi xóa. Chỉ dọn thư mục tạm của lần demo, giữ nguyên repo và venv.

```powershell
$target = (Resolve-Path -LiteralPath $env:DEMO_DIR).Path
$tempRoot = (Resolve-Path -LiteralPath $env:TEMP).Path.TrimEnd('\\')
if ((Split-Path $target -Parent) -ne $tempRoot -or
    (Split-Path $target -Leaf) -notmatch '^wifi-app-demo-[0-9a-f]{32}$' -or
    ((Get-Item -LiteralPath $target).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Unexpected demo directory'
}
Write-Output $target
Remove-Item -LiteralPath $target -Recurse -Confirm
Remove-Item Env:DEMO_DIR, Env:DEMO_TOKEN -ErrorAction SilentlyContinue
git status --short
```

Đóng terminal dùng cho demo và hủy token dùng một lần. Không stage model, manifest, CSV, snapshot hay SQLite.

## 9. Bằng chứng và giới hạn

Đối chiếu kết quả ở mục 1 của hướng dẫn này với [DOC-02](DOC_02_APP_GUIDE.md), mục 1.2. Trong cả ba terminal, executable, prefix và pip phải thuộc cùng venv XGBoost, khác với Python gốc. Demo không yêu cầu cài thêm venv APP-only.

Lần kiểm tra tự động truyền token ngẫu nhiên qua môi trường của riêng API/client và chạy cùng các đoạn Python bằng tiến trình con. Chưa diễn tập nhập prompt PowerShell thủ công, cài mới từ máy sạch hoặc đánh giá khả năng triển khai chính thức. Không dùng TestClient/AppTest để chứng minh hai tiến trình.
