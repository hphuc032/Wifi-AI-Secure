# APP-QA-02 — Biên bản kiểm thử API, Dashboard và SQLite

**Kết luận cho APP tại SHA đã kiểm tra: PASS trong phạm vi regression kỹ thuật.** XGBoost SYNTHETIC / EXPERIMENTAL ONLY. G2/G3/G4 **BLOCKED**, official inference **DISABLED**. Chưa nghiệm thu G5.

## 1. Phạm vi và môi trường

- Branch `feature/app-qa02-verification`. HEAD và develop cùng [ad4a9829270c63ac52e333f3da5f5886a7994fe3](https://github.com/hphuc032/Wifi-AI-Secure/commit/ad4a9829270c63ac52e333f3da5f5886a7994fe3), PR #26. Working tree sạch trước audit. Phạm vi theo [QA-02, Wave 5](../PARALLEL_WORK_MATRIX.md).
- Windows x64, platform.platform() trả Windows-10-10.0.26300-SP0. CPython 3.11.9 AMD64, venv có sẵn tại .venv-xgb. pytest 9.2.0, FastAPI 0.165.0, Starlette 1.10.0, httpx 0.28.1, Streamlit 1.67.0, XGBoost 3.1.3, NumPy 2.4.6, Uvicorn 0.54.0. Không cài mới dependency.
- [tests/api](../../tests/api) gồm 14 module, 343 ca. [tests/app](../../tests/app) gồm 10 module, 84 ca. Đếm node pytest sau tham số hóa. Dùng TestClient, ASGI, Streamlit AppTest, DB tạm và fixture synthetic. Không sử dụng TestClient như bằng chứng chạy hai tiến trình.
- Không có test_replay_dashboard_e2e.py hoặc APP_LOCAL_DEMO_GUIDE.md tại SHA này. Không cộng số test hoặc kết quả trình duyệt từ branch khác.

## 2. Lệnh tái lập và kết quả

Chạy PowerShell từ gốc checkout có sẵn môi trường trên. Không cấu hình WIFI_ZENODO_ROOT cho lần này. Nếu dùng môi trường khác, đối chiếu [APP](../../requirements-app.txt) và [AI](../../requirements-ai-xgboost.txt) trước khi so kết quả.

```powershell
git status --short
git rev-parse HEAD develop
$py = '.\.venv-xgb\Scripts\python.exe'
& $py -c "import sys,platform,importlib.metadata as m;print(sys.executable,sys.version,platform.platform());print([(n,m.version(n)) for n in ['pytest','fastapi','starlette','httpx','streamlit','xgboost','numpy','uvicorn']])"
& $py -m pip check
& $py -m pytest tests/api tests/app -q -rs --tb=short
& $py -m pytest tests -q -rs --tb=short
& $py -m pytest tests/api tests/app --collect-only -q
```

| Suite | Pass | Fail | Skip | Warnings | Thời gian | Exit |
|---|---:|---:|---:|---:|---:|---:|
| API + APP | 427 | 0 | 0 | 2 | 42,97 s | 0 |
| Toàn bộ pytest tests | 681 | 0 | 3 | 2 | 62,13 s | 0 |

Suite đầy đủ đã bao gồm 427 ca APP. pip check trả No broken requirements found, exit 0. Hai cảnh báo lặp lại ở cả hai lượt:

1. fastapi/telemetry/_api.py:10, DeprecationWarning về opentelemetry._logs, khuyến nghị opentelemetry.logs.
2. fastapi/testclient.py:1, StarletteDeprecationWarning về httpx với TestClient, khuyến nghị httpx2. Chưa thay dependency trong QA.

Ba ca DATA bị skip vì thiếu WIFI_ZENODO_ROOT: tests/data/test_data08_audit.py:161 (PKL), tests/data/test_preprocessing_real_pkl.py:19 (Zenodo v1), tests/data/test_splitter.py:193 (PKL smoke). Không tính là PASS. Pytest mặc định không chạy bộ unittest riêng check_xgboost_runtime.py. Không xác nhận lại parity cross-version tại lượt QA này.

## 3. Ma trận thực thi

Các tên dưới đây thuộc hai thư mục test ở mục 1, bỏ tiền tố test_ và đuôi .py. Mỗi hàng đều PASS trong lần chạy API + APP.

| Nhóm | Module và số ca | Bằng chứng |
|---|---|---|
| Health, schema | health 4, schemas 59, sqlite_schema 14 | Kiểu dữ liệu, giá trị nullable, ID và ràng buộc lưu trữ. Health không chứng nhận runtime đã nạp. |
| Event HTTP và DB | event_persistence 52, event_services 16 | Validation, 404/409/422, lỗi DB, duplicate cùng ID đồng thời chỉ một insert, trigger rollback, mở lại DB và đọc event cũ. |
| Summary | event_summary 7 | Toàn DB, UTC qua nửa đêm, lọc nguồn, snapshot nhất quán khi ghi đồng thời, event ID summary và lỗi ngày lưu sai. |
| Predictor và bridge | mock_predictor 26, predictor_integration 41, data_predictor_bridge 35 | Metadata, schema, feature order, dtype, số hữu hạn, giới hạn batch, snapshot và từ chối state experimental trong chế độ chính thức. |
| Alert | alert_rules 40 | Severity qua policy, điều kiện calibration và nhánh anomaly độc lập. Không gán điểm khi thiếu dữ liệu. |
| Inference | experimental_inference 25 | Bearer thiếu/sai, input sai, batch rỗng, predictor/policy lỗi không ghi event, lỗi ghi báo prefix, body đúng ngưỡng và vượt ngưỡng qua header/stream/khai thiếu. |
| Replay | experimental_replay 8, replay_repository 4, replay_runtime 12 | CSV lỗi cuối file, key trùng, raw/prepared 1 và 256 hàng, startup lỗi, đổi weights cùng tên/version, thay runtime khi đang xử lý, restore, pin thiếu, rollback, PARTIAL và COMPLETED. |
| Dashboard | dashboard 2, dashboard_layout 5, mock_dashboard 2, mock_events 3, persisted_dashboard 16, dashboard_metrics 7 | Điều hướng, phân biệt nguồn, bảng persisted, KPI/biểu đồ từ summary, DB rỗng, rate null, lỗi không fallback, ẩn anomaly không hữu hạn. |
| History và alert UI | detection_history 11, alert_management 10 | Lọc trước phân trang, chi tiết, không có dữ liệu, timeout và lỗi HTTP, cảnh báo log đã rút gọn. |
| CSV và E2E | csv_replay 27, inference_dashboard_e2e 1 | Upload hai cột chỉ validate, kiểm giới hạn. E2E riêng với fake predictor trên cùng SQLite hiển thị 3 events, 2 alerts ở Overview. Không chứng minh CSV 16 cột xuyên tới UI tại SHA này. |

### Điều kiện và giới hạn

- [ExperimentalInferenceRoute](../../src/api/routes.py) kiểm Content-Length trước bearer. Header lỗi có thể trả 400 hoặc quá lớn trả 413 trước 401. Giới hạn 2 MiB cho inference và 1 MiB cho upload replay. Đếm byte thực khi nhận stream. Bộ test ASGI declared/streamed/understated kiểm inference. Probe mục 4 bổ sung 413 cho upload có Content-Length. Không suy rộng bearer sang API legacy.
- [Inference](APP-INT-03_INFERENCE_ORCHESTRATION.md) không idempotent. Khi lỗi ghi, đối chiếu ID đã commit trước khi thử lại. [Replay](APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md) có transaction từng batch. Giữ prefix khi batch sau lỗi, retry đúng range không chèn thêm. Mismatch trả 409 và không commit kết quả. Thử nghiệm concurrent duplicate ở đây là cùng event ID, không chứng minh mọi race giữa nhiều worker replay.
- [Repository](../../src/database/repository.py) đóng connection bằng closing bao quanh transaction. Test replay trực tiếp đóng connection, thoát TestClient, kiểm state runtime được xóa và unlink DB trên Windows. Bằng chứng là xóa thành công DB ở các ca đã kiểm. Không đo mọi file handle toàn tiến trình hoặc dừng đột ngột khi đang ghi.

## 4. Kiểm tra bổ sung về log, auth và shutdown

Đã chạy đoạn dưới ngoài pytest trong một tiến trình mới. Dùng load giả lập ném lỗi chứa đường dẫn đánh dấu và token ngẫu nhiên giữ trong bộ nhớ. Đây là phép kiểm lỗi có kiểm soát, không thay thế test loader thật trong test_replay_runtime.py.

```powershell
$py = '.\.venv-xgb\Scripts\python.exe'
@'
import asyncio, io, logging, secrets, tempfile
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
from src.api.main import create_app

token = secrets.token_urlsafe(32)
marker = "QA_PRIVATE_" + secrets.token_hex(8)
logs = io.StringIO()
logging.basicConfig(stream=logs, level=logging.INFO, force=True)
with tempfile.TemporaryDirectory() as tmp:
    db = Path(tmp) / "qa.db"
    model = str(Path(tmp) / (marker + ".model"))
    def fail():
        raise ValueError(model)
    app = create_app(db, experimental_inference_token=token,
                     experimental_replay_runtime=SimpleNamespace(load=fail))
    async def denied(path):
        messages = []
        async def receive():
            raise AssertionError("body read before authentication")
        async def send(message):
            messages.append(message)
        await app(dict(type="http", method="POST", path=path, headers=[],
                       query_string=b"", scheme="http", root_path=""), receive, send)
        assert messages[0]["status"] == 401
    with TestClient(app) as c:
        for path in ["/experimental/replays", "/experimental/inference"]:
            asyncio.run(denied(path))
        h = {"Authorization": "Bearer " + token, "Content-Type": "text/csv",
             "Idempotency-Key": "c"*32, "X-Replay-Manifest": "{}"}
        replies = [c.post("/experimental/replays", headers=h, content=marker),
                   c.post("/experimental/replays", headers=h, content=b"x"*(1048576+1)),
                   c.post("/experimental/inference", headers={"Authorization":"Bearer "+token},
                          json={"rows":marker})]
        codes = [r.status_code for r in replies]
        print(codes)
        assert codes == [503, 413, 422]
        assert c.get("/events").json() == []
    captured = logs.getvalue()
    assert "Experimental replay runtime unavailable" in captured
    assert all(v not in captured + str([r.text for r in replies]) for v in (token,marker,model))
    assert app.state.replay_execution is None
    db.unlink()
print("QA probe PASS")
'@ | & $py -
```

Kết quả thực tế: `[503, 413, 422]`, `QA probe PASS`. Hai POST thiếu bearer trả 401 mà không gọi receive. Với token hợp lệ, replay unavailable trả 503, CSV 1 MiB + 1 byte trả 413, JSON inference sai trả 422. GET /events rỗng. Sau shutdown không còn replay_execution, xóa DB thành công. Có cảnh báo Starlette như trên.

[main.py](../../src/api/main.py) log loại lỗi DB hoặc thông báo runtime cố định. [alerts.py](../../src/app/alerts.py) ghi warning vận hành. test_http_sanitizes_storage_failures và test_alerts_report_api_failure kiểm caplog. Probe bắt được log lỗi startup mong đợi và không thấy token, đường dẫn giả lập hay marker input trong log Python thu được hoặc ba phản hồi. Chưa kiểm toàn bộ stdout/stderr, access log Uvicorn, proxy, collector hay mọi ngoại lệ bên thứ ba. Không dùng token thật để tái lập.

## 5. Vấn đề mở và điều kiện phát hành

| Ưu tiên | Hạng mục | Owner và điều kiện đóng |
|---|---|---|
| P0 · G4 | Bằng chứng tại baseline còn tách replay synthetic và Overview fake predictor | APP chạy lại khi nhánh E2E/demo đã tích hợp vào release candidate. Đối chiếu cùng event ID trên ba trang, restart, retry và cleanup với hai tiến trình thật. |
| P0 · official | [Readiness](APP_G2_INTEGRATION_READINESS.md) còn thiếu lineage, split độc lập, audit leakage, TRAIN_ONLY, model và loader đã duyệt | DATA/AI bàn giao đúng release, APP đối chiếu và nhóm duyệt riêng G2/G3 trước E2E chính thức. Không đổi scope fixture. |
| P1 · QA | Probe bổ sung chưa phải regression tự động. Chưa có bằng chứng tại đây cho streamed replay vượt 1 MiB, replay nhiều worker hoặc log triển khai | APP cân nhắc đưa probe vào CI, bổ sung test stream replay và kiểm log đã che dữ liệu trong môi trường đích. Xác nhận giới hạn worker và truy cập trước demo ngoài loopback. |
| P1 · G5 | Chưa cài lại máy sạch, ba ca PKL chưa chạy và suite AI độc lập ngoài pytest | APP diễn tập DOC-02 trên máy sạch. DATA/AI cung cấp kết quả riêng hoặc ghi giới hạn được duyệt. Chốt SHA và dependency trước release. |
| P2 · maintenance | Hai cảnh báo deprecation | APP theo dõi phiên bản tương thích, chạy suite trước thay dependency. |

**Quyết định:** Không có lỗi production được tái hiện buộc sửa trong phạm vi đã chạy. Chấp nhận bằng chứng QA-02 cho APP kỹ thuật tại SHA nêu trên. Các mục mở vẫn cần đối chiếu trước release. Không dùng kết quả này để mở gate hoặc kích hoạt official inference.
