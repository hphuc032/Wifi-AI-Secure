# APP Completion Audit — Tiến Đạt

Branch `feature/app-completion-audit` · HEAD, develop local và origin/develop tại lúc kiểm tra cùng ở `ad4a9829270c63ac52e333f3da5f5886a7994fe3` (PR #26). Phạm vi theo [ma trận công việc](../PARALLEL_WORK_MATRIX.md) và [phân công](../WORK_PLAN.md). Chỉ kiểm kê và đề xuất, không cấp quyền triển khai.

**Kết luận:** APP đã có hai luồng synthetic được kiểm thử riêng. Còn thiếu bằng chứng từ cùng một CSV qua replay, cảnh báo, SQLite đến các trang Dashboard. Tiến Đạt có thể hoàn thiện demo kỹ thuật, QA và tài liệu ngay. G2/G3/G4 vẫn **BLOCKED**, G5 chưa đủ bằng chứng, official inference **DISABLED**.

## 1. Phương pháp và bằng chứng

- Đối chiếu lịch sử develop theo first-parent, code, test và tài liệu. Các mốc chính gồm #5 dashboard, #7 skeleton, #8 mock events, #10 adapter, #12 event ID, #13 bridge và inference, #14 persisted UI, commit 0be377e metrics, #16 E2E, #18 CSV validation, #24 XGBoost runtime, #26 readiness. Tên PR không thay thế tiêu chí nghiệm thu.
- Đã chạy trên Windows với Python 3.11.9 trong .venv-xgb, tắt ghi bytecode và cache pytest. Lệnh `python -B -m pytest tests/api tests/app -q -rs --tb=short -p no:cacheprovider` cho **427 passed, 0 failed, 0 skipped, 2 warnings** trong 47,97 giây. Cảnh báo deprecation liên quan FastAPI/OpenTelemetry và Starlette/httpx. Đây là suite API + APP tại HEAD, chưa chạy lại full repository, AI isolated, browser thật hay cài máy sạch trong audit này.
- DONE áp dụng cho đầu ra cụ thể của wave đã có hành vi và test. PARTIAL có một phần hoạt động nhưng thiếu bước hoặc bằng chứng. BLOCKED khi đầu ra chính phụ thuộc phê duyệt bên ngoài. NOT_STARTED chỉ dùng khi chưa tìm thấy triển khai trong baseline. Dòng con không cộng vào tổng task cha.

## 2. Ma trận milestone

Đường dẫn trong bảng tính từ gốc repo. Tên test dưới api/ và app/ lần lượt thuộc [tests/api](../../tests/api) và [tests/app](../../tests/app).

| Task | Trạng thái | Bằng chứng và giới hạn |
|---|---|---|
| APP-00 · môi trường và entry point | DONE | [Setup](APP-00_SETUP.md), requirements-app.txt, src/api/main.py và src/app/main.py. api/test_health.py và app/test_dashboard.py chạy được trong môi trường hiện có. Cài mới thuộc DOC-02/G5. |
| APP-01 · skeleton | DONE | #7, [API/UI](APP-01_API_UI_SKELETON.md), src/database/schema.sql. api/test_health.py và api/test_sqlite_schema.py kiểm endpoint và schema. |
| APP-02 · sự kiện mock | DONE | #8, src/app/mock_events.py và mock_dashboard.py. app/test_mock_events.py và test_mock_dashboard.py kiểm fixture và hiển thị có nhãn demo. |
| APP-03 · layout Detection/History | DONE | src/app/main.py và dashboard_views.py, app/test_dashboard_layout.py kiểm điều hướng, lọc mock, dữ liệu rỗng, Evaluation chưa có số liệu. |
| APP-04 · nhận và lưu event | DONE | [SQLite API](APP-04_SQLITE_API.md), routes.py → services.py → repository.py. api/test_event_persistence.py kiểm round-trip, trùng ID, mở lại DB và rollback. POST /events nhận event đã tạo. |
| APP-05 · lọc và chi tiết | DONE | [History](APP-05_DETECTION_HISTORY.md), src/app/history.py, app/test_detection_history.py. Có phân trang, lọc theo nhãn/cờ alert và chi tiết theo ID. |
| APP-06 · trạng thái alert và log | PARTIAL | [Alert Management](APP-06_ALERT_MANAGEMENT.md), schemas.py, src/app/alerts.py, app/test_alert_management.py kiểm alert=true, chi tiết và log lỗi tải. Chưa có quyết định liệu cờ alert đủ nghiệm thu hay cần acknowledged/resolved. Không tự mở rộng schema. |
| APP-07 · service và repository | DONE | [Service](APP-07_BACKEND_SERVICES.md), EventService và EventRepository, api/test_event_services.py và test_event_persistence.py kiểm service, transaction và duplicate đồng thời. |
| APP-08 · rules và metrics placeholder | DONE | [Rules](APP-08_ALERT_RULES.md), src/alerts/rules.py, api/test_alert_rules.py kiểm label, calibration và anomaly. app/test_dashboard_metrics.py kiểm metrics persisted. Policy chính thức vẫn cần duyệt riêng. |
| APP-09 · adapter mock | DONE | [Mock predictor](APP-09_MOCK_PREDICTOR.md), src/api/predictor.py và predictor_integration.py. api/test_mock_predictor.py và test_predictor_integration.py kiểm metadata/input/output. |
| APP-10 · tích hợp Predictor thật | BLOCKED | #10, #13, [bridge](APP-INT-02_DATA_PREDICTOR_BRIDGE.md), api/test_data_predictor_bridge.py. Adapter và runtime XGBoost synthetic đã kiểm thử. Thay bằng Predictor chính thức cần G2 + G3, bundle và loader được duyệt. |
| APP-11 · inference đến Dashboard | PARTIAL | #13/#14/#16, [E2E](APP-11_3_E2E_ACCEPTANCE.md), app/test_inference_dashboard_e2e.py chứng minh fake predictor → alert → SQLite → Overview. Chưa chạy cùng artifact chính thức qua toàn luồng. |
| APP-12 · replay đến lịch sử | PARTIAL | #18 và #24 kiểm từng đoạn. Chưa có demo tái lập xuyên suốt từ CSV tới History/Alerts. Chưa có artifact chính thức. |
| ↳ APP-12.1 · validation | DONE | [CSV preparation](APP-12_1_CSV_REPLAY_PREPARATION.md), csv_replay.py và csv_replay_view.py. app/test_csv_replay.py kiểm schema, giới hạn và upload chỉ validate. |
| ↳ APP-12.2 · backend EXPERIMENTAL | DONE | [Replay contract](APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md), replay_runtime.py, replay_routes.py và replay_repository.py. api/test_experimental_replay.py, test_replay_runtime.py và test_replay_repository.py kiểm XGBoost synthetic, pin, swap, retry, rollback và cleanup. Chỉ kết luận cho backend kỹ thuật. |

Tổng APP-00…12 theo phạm vi wave: **9 DONE, 3 PARTIAL, 1 BLOCKED**. Không dùng số này để suy ra phần trăm sẵn sàng phát hành.

## 3. Demo nào đã chạy được?

| Luồng | Bằng chứng thực thi | Mắt xích còn thiếu |
|---|---|---|
| MOCK / DEMO trong bộ nhớ | [Navigation](../../src/app/main.py) cho chọn nguồn tại Tổng quan, AI Detection, Attack History. Test layout và mock đã đạt. | Không chứng minh inference hoặc persistence. Model Evaluation đang chờ báo cáo AI. |
| Event synthetic → SQLite → giao diện | POST /events với DB thử nghiệm, GET /events và chi tiết. Test History/Alerts đọc API, kiểm trang rỗng và lỗi. | Cần kịch bản vận hành chung cho người demo, DB riêng và cách dọn dữ liệu. Event nhập tay không phải output model. |
| FeatureBatch → inference thử nghiệm → Overview | [AppTest](../../tests/app/test_inference_dashboard_e2e.py) dùng chung TestClient và SQLite, 3 events, 2 alerts, 1 non-alert, 66,7%. Kiểm provenance, score và lỗi không fallback. | Fake predictor và HTTP nội tiến trình. Chưa chứng minh hai tiến trình thật hoặc replay CSV. |
| CSV Offline | [UI upload](../../src/app/csv_replay_view.py) kiểm demo_count và demo_signal, hiển thị lỗi hoặc số hàng. | Không gửi request inference, không ghi DB. Hai cột demo không thể gửi thẳng cho replay 16 feature. |
| CSV 16 feature → XGBoost → SQLite | [Runtime tests](../../tests/api/test_replay_runtime.py) tạo export tạm, dùng raw/prepared 1 và 256 hàng, xác minh prediction, retry và số event. | Chưa chứng minh cùng replay xuất hiện đúng trong Overview, Detection History và Alert Management. Chưa thấy client replay trong src/app hoặc launcher demo có cấu hình sẵn. |

**Ranh giới demo.** [main.py API](../../src/api/main.py) dùng app = create_app() mặc định, không tự gắn predictor hoặc ReplayRuntimeConfig. Chỉ khởi động Uvicorn không đủ để chạy inference. Cần server factory được cấu hình rõ ràng với token, policy và bốn đường dẫn trusted. [AI handoff](../ai/AI_APP12_RUNTIME_HANDOFF.md) hướng dẫn tạo fixture dùng một lần. Ưu tiên chứng minh bằng client API có hướng dẫn trước. Nút chạy replay trên Streamlit là lựa chọn UX cần chốt, không phải điều kiện tự thêm vào G4.

## 4. Đối chiếu hành vi vận hành

| Phần | Đã có | Điểm cần QA hoặc quyết định |
|---|---|---|
| Dashboard và Detection | [Metrics](../../src/app/dashboard_metrics.py) gọi GET /dashboard/event-summary dùng SQL toàn tập, KPI và biểu đồ. AI Detection persisted hiển thị dự đoán đã lưu. [Event table](../../src/app/event_table.py) tách confidence, anomaly và severity theo trường có sẵn. | Không coi số alert là số tấn công xác nhận. So event ID và source từ cùng DB, không lấy số trang làm tổng. Không giới thiệu AI Detection như live capture. |
| History và Alerts | GET /events hỗ trợ limit, offset, predicted_label và alert. Summary có source riêng. Detection History và Alert Management luôn persisted. Attack History dùng lại history. | Không giả định có lọc replay_id, ngày, severity hoặc nguồn trên list. Demo dùng DB chuyên biệt và kiểm đúng ID qua nhiều trang. Quyết định phạm vi vòng đời alert trước khi thêm thao tác. |
| Auth và validation | [Routes](../../src/api/routes.py) có bearer cho experimental khi cấu hình, giới hạn body inference 2 MiB, upload replay 1 MiB, kiểm byte stream. [Replay](../../src/api/replay_routes.py) kiểm CSV, manifest và batch 1–256. Test auth, oversized, invalid, missing predictor, legacy writes. | Không suy rộng bearer sang /events và dashboard. Chỉ demo nội bộ trên loopback, xác nhận phạm vi truy cập trước khi mở ra mạng. QA cần chứng minh request bị từ chối không gây side effect. |
| Lỗi, retry và persistence | [Inference](APP-INT-03_INFERENCE_ORCHESTRATION.md) chuẩn bị prediction và alert trước khi ghi, lỗi DB có thể để lại prefix ID. Replay có Idempotency-Key, pin identity, byte hash, mapping hàng và BEGIN IMMEDIATE theo batch. | Không retry mù POST inference. Với replay, đọc trạng thái sau mất phản hồi, retry đúng range, giữ prefix. PARTIAL có thể tiếp tục, FAILED cần policy reset. COMPLETED xóa payload. Cần hướng dẫn retention cho run dở dang. |
| Logging | API main log loại lỗi storage/startup, Alert Management log warning cố định hoặc mã HTTP. api/test_experimental_inference.py kiểm các loại lỗi, app/test_alert_management.py kiểm log. | Chưa có báo cáo QA tổng hợp log qua cả API và UI. Kiểm lỗi bằng mã an toàn, không ghi bearer, hàng CSV, feature, artifact path hoặc stack trace vào phản hồi. Không mặc định cần thêm audit table. |

## 5. Backlog và phụ thuộc

P0 chặn bằng chứng G4, P1 cần cho bàn giao G5, P2 là cải tiến sau khi thống nhất phạm vi. Đây là ưu tiên đề xuất.

| Ưu tiên | Trạng thái | Việc và tiêu chí đóng | Owner |
|---|---|---|---|
| P0-A | NOT_STARTED | Test nối replay synthetic với cả ba trang persisted bằng cùng DB. Có alert và non-alert do policy fixture, giữ hàng trùng, đúng ID, provenance và summary sau retry. | APP tự làm |
| P0-B | PARTIAL | Chuẩn bị đường chạy demo kỹ thuật tái lập trên DB mới, hướng dẫn cấu hình riêng, tạo run, chạy batch, xem trạng thái và đối chiếu giao diện. Không ghép upload hai cột vào API 16 cột. | APP tự làm với fixture đã duyệt |
| P0-C | BLOCKED | [Readiness](APP_G2_INTEGRATION_READINESS.md) yêu cầu lineage, split độc lập, 7 leakage + 2 provenance, state TRAIN_ONLY và bằng chứng raw/prepared. Sau đó cần lựa chọn AI-10 bằng Validation, loader an toàn cho họ thắng, class order, parity, calibration và policy phù hợp. Không chuyển scope synthetic thành official. | DATA, AI, APP review |
| P0-D | BLOCKED | Chốt Predictor API tại G3 so với AI-11 sau G3, rồi mới tích hợp theo quyết định chung. Đóng băng model/state/ngưỡng trước AI-13, đánh giá Test độc lập. Chạy lại E2E trên đúng release được phép. | Ba bên, Tiến Đạt điều phối G4 |
| P1-A | PARTIAL | QA-02 có suite nhưng thiếu biên bản theo SHA về API/DB/dashboard/errors, log, restart, mất response, cleanup Windows, warnings và xử lý regression. Ghi bằng chứng chạy máy sạch, test bị bỏ qua và lý do. | APP |
| P1-B | PARTIAL | DOC-02 cần sửa [README](../../README.md) còn trỏ requirements.txt không có trong baseline và nói entry point sẽ bổ sung. Liên kết [setup](APP-00_SETUP.md), requirements-app.txt, profile AI tách riêng, API, dashboard, xử lý lỗi, giới hạn và demo guide. | APP phối hợp owner README |
| P1-C | NOT_STARTED | Chưa thấy checklist release APP tập trung và biên bản diễn tập trên máy sạch. Chốt version code, dependencies, DATA/model, checksum, policy, test report, giới hạn và người duyệt. | APP chuẩn bị, cả ba duyệt |
| P1-D | PARTIAL | Xác nhận bằng văn bản phạm vi APP-06, log tối thiểu, retention và vận hành local. Nếu cần workflow acknowledge/resolve, mở review contract riêng. | APP + nhóm |
| P2 | NOT_STARTED | Chỉ khi được duyệt mới thêm điều khiển replay trong UI, bộ lọc nâng cao hoặc workflow alert mở rộng. PCAP/live capture là wave tùy chọn sau G4. | APP + nhóm |

## 6. Thứ tự PR nhỏ đề xuất

Tại lúc kiểm tra [danh sách PR mở](https://github.com/hphuc032/Wifi-AI-Secure/pulls), #27 đang review thiết kế validator APP, #25 reconstruction DATA, #23 AI-10, #22 AI-09, #11 AI skeleton. Không tính code chưa merge làm baseline. Tránh file thiết kế của #27, docs/data, docs/ai, src/data, src/models, src/training và test của các nhánh đó. Kiểm lại diff PR mở trước mỗi nhánh, đặc biệt README dùng chung.

1. **Test E2E synthetic** · thêm riêng tests/app/test_replay_dashboard_e2e.py cho P0-A, tái sử dụng helper công khai và fixture tạm. Nếu lộ lỗi, tách bản sửa tối thiểu kèm test đỏ trước/sau. Không đổi endpoint.
2. **Kịch bản demo local** · docs/app/APP_DEMO_GUIDE.md và nếu cần launcher chỉ dùng cho demo với test riêng. Chỉ dẫn tạo DB tạm, khởi động API/UI, gửi CSV bằng client, đối soát ID và retry, dừng và cleanup. Không commit artifact hoặc token.
3. **QA-02** · bổ sung test thiếu theo các ca trên, biên bản docs/app/QA_02_APP.md và quyết định APP-06. Tách mọi thay đổi contract sang PR được phê duyệt.
4. **DOC-02** · PR README gọn liên kết tài liệu đã chạy thử, API, dashboard và demo. Xác nhận người khác làm theo được. Không ghi đè tài liệu validator #27.
5. **Release rehearsal** · checklist riêng trong docs/app, chạy trên máy sạch, lưu evidence technical có SHA. Không gọi lần diễn tập synthetic là G4/G5.
6. **Sau phê duyệt DATA/AI** · tách kiểm hồ sơ offline theo thiết kế đã duyệt, tích hợp predictor, rồi E2E chung và cập nhật evidence release theo từng PR. Không tự triển khai validator từ PR đang review.

## 7. Điều kiện nghiệm thu

### Trước khi trình G4

- [ ] APP chứng minh replay kỹ thuật từ CSV đúng schema đến prediction, policy, SQLite, History, Alerts và summary trên cùng DB. So hàng, event ID, severity, confidence nullable và anomaly riêng. Retry không nhân đôi, lỗi không làm mất prefix.
- [ ] G2 và G3 có quyết định riêng, chốt chuỗi bằng chứng release → split → Train state → model → policy. Không dùng metadata do caller khai để xác nhận nguồn.
- [ ] Ba bên chạy lại cùng artifact được duyệt, đối chiếu output, alert và dashboard, ghi kết quả, giới hạn, phiên bản và bằng chứng đánh giá AI theo kế hoạch. Tiến Đạt điều phối, không tự ký thay nhóm.

### Trước khi trình G5

- [ ] QA-02 cùng QA-01/03 đạt trên release candidate đã xác định. Ghi lệnh, số pass/fail/skip, warnings, kiểm dependencies, lỗi còn mở và quyết định xử lý.
- [ ] Người khác cài từ README trên máy sạch, khởi động hai tiến trình, kiểm health, chạy demo, kiểm persistence sau restart và cleanup theo guide. DOC-02 khớp với phiên bản phát hành.
- [ ] Cả ba xác nhận report, demo, model/data version, giới hạn, phạm vi truy cập và trạng thái G4. Không có token, dataset riêng tư hoặc artifact tạm trong bản phát hành. Quyết định G5 được ghi riêng.
