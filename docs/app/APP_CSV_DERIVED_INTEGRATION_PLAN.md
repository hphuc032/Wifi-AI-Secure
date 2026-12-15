# APP-FINAL-04B — Kế hoạch tích hợp CSV-derived

**Quyết định hiện tại: BLOCKED cho replay CSV-derived.** Chỉ chuẩn bị thiết kế và ca nghiệm thu. Không tạo split, fit preprocessing, huấn luyện hay bật inference. Official inference DISABLED. G2/G3/G4 BLOCKED, G5 chưa phê duyệt.

## Phạm vi và bằng chứng

Đối chiếu branch `feature/app-csv-derived-integration` tại `c3d2806e98c13e647cd62b4463598c5ff20d27b0`, trùng develop sau merge PR #36. [Bằng chứng APP trước đó](APP_AI_ARTIFACT_ACCEPTANCE.md) chỉ áp dụng cho ZIP XGBoost synthetic 16 cột đã ghim. Không chuyển kết quả, class order, digest hay ngưỡng từ gói đó sang CSV-derived.

### Trạng thái bàn giao tại PR #37

| Hạng mục | Bằng chứng | Quyết định APP |
|---|---|---|
| DATA Wave 2 | GitHub xác nhận nhánh `feature/data-awid3-csv-derived-wave2` tại [efa1671fdcce3775100fed3fb7992b0ea1e7485a](https://github.com/hphuc032/Wifi-AI-Secure/commit/efa1671fdcce3775100fed3fb7992b0ea1e7485a). | PUBLISHED. Đã kiểm tra revision và tài liệu nguồn. Chưa nghiệm thu dataset, sequence, split hay model. |
| M2 synthetic binary | AI báo có XGBoost `m2-xgb/v1`, 9 Raw → 71 Prepared, 257 vector tham chiếu. | REPORTED / NOT VERIFIED. Chưa kiểm file, chưa chấp nhận. |
| M2 synthetic multiclass | AI báo có XGBoost cùng format và chiều đầu vào, 257 vector tham chiếu. | REPORTED / NOT VERIFIED. Cần hồ sơ và kết quả riêng. |
| Model dữ liệu thật | Chưa có bằng chứng APP nhận bundle gắn split đã duyệt và state TRAIN_ONLY. | BLOCKED. Không dùng M2 synthetic thay cho handoff dữ liệu thật. |

[README Wave 2 tại commit đã đối chiếu](https://github.com/hphuc032/Wifi-AI-Secure/blob/efa1671fdcce3775100fed3fb7992b0ea1e7485a/src/data/awid3_csv_derived/README.md) chỉ dẫn lấy thứ tự từ `manifest.spec.raw` (9), `manifest.spec.prepared` (71) và `manifest.classes` (14, Normal ở index 0). Đây là baseline DATA thử nghiệm. Khi nhận gói, kiểm manifest và digest thực tế. Không suy ra positive class hay thứ tự cột xác suất của model từ index này.

**Đánh giá thăm dò chỉ dùng Train/Validation. Không có Test trong phạm vi này.** Chỉ fit trên Train khi được phép, giữ Validation riêng để đánh giá. Việc công bố Wave 2 không cấp phép temporal split hoặc train dữ liệu thật. Sequence vẫn chờ bằng chứng và quyết định của owner.

### Hai đường tiếp nhận

- **Synthetic M2** — Có thể kiểm hồ sơ riêng từng model khi nhận file và SHA-256 qua kênh độc lập. Xác minh format, task, model_name, model_version, fingerprint, state synthetic và oracle theo [checklist](APP_MODEL_HANDOFF_CHECKLIST.md). Binary và multiclass có thể khác class_order và shape xác suất. Nếu xác nhận đủ 257 hàng tương ứng trong từng gói, chạy cả Raw và Prepared theo 256 + 1. So từng hàng, đặc biệt index 255 và 256. Không tạo thêm vector nếu thiếu.
- **Dữ liệu thật** — Các điều kiện bên dưới áp dụng độc lập với kết quả synthetic. Cần sequence, phê duyệt split và quyền train riêng trước khi tạo bằng chứng thực. Không đổi nhãn state synthetic thành TRAIN_ONLY.

Đối chiếu chỉ đọc tại ref cục bộ `origin/feature/data-awid3-csv-derived-wave1`, SHA `7f7490755501da74723f563fae698a9c6d462de9`, thư mục `docs/data/awid3_csv_derived_v0_1_0/`. Hai tệp `AWID3_RAW_FEATURE_CONTRACT_V1.json` và `AWID3_MODEL_FEATURE_CONTRACT_V1.json` có trạng thái DRAFT, phiên bản 1.0.0-draft.1. Bản nháp tách header nguồn 254 trường khỏi chín đầu vào đề xuất. Thứ tự Prepared trong nháp gồm hai trường đầu, 64 cột fc_pair_00…63 và năm cờ, dtype float64. Đây là căn cứ để thiết kế kiểm thử thay đổi chiều. Không hardcode các tên, công thức hoặc dtype này làm contract Wave 2. `SPLIT_STRATEGY_PROPOSAL.md` là đề xuất, không phải manifest partition đã duyệt.

## Điểm chặn theo đường đi của dữ liệu

| Thành phần hiện có | Hành vi đã kiểm tra | Hệ quả và yêu cầu trước khi tích hợp |
|---|---|---|
| [FastAPI lifespan](../../src/api/main.py) và [routes](../../src/api/routes.py) | create_app nhận cấu hình runtime phía server. Lỗi load cô lập replay. ExperimentalInferenceRoute giới hạn replay upload 1 MiB, inference JSON 2 MiB. POST /experimental/inference giới hạn tên và độ rộng hàng tối đa 16. | Giữ bearer, kiểm byte trước parse, không dùng inference JSON hoặc POST /events để lách replay. Lỗi startup phải giữ API đọc hoạt động. |
| [ReplayManifest, _csv_schema, _extract_rows](../../src/api/replay_routes.py) | feature_columns tối đa 32, sau đó buộc đúng feature_00…feature_15 float64 cho cả hai mode. Mapping/schema 1.0, fit_scope EXPERIMENTAL, parser dùng float cho mọi cột. Header manifest tối đa 8192 byte, batch 1–256. | Raw 9 sai schema. Prepared 71 vượt trần ngay trước validator. TRAIN_ONLY không biểu diễn được. Cần profile mới được duyệt riêng cho khai báo, parsing, kiểm header và đọc lại batch. |
| [CSV reader](../../src/app/csv_replay.py) và [CSV Offline](../../src/app/csv_replay_view.py) | CsvLimits mặc định 32 cột, 10.000 hàng, 16 KiB/dòng, 1 MiB/file, chỉ int/float. UI demo chỉ kiểm demo_count, demo_signal. | Đo kích thước byte thực với CSV và header mới. Đề xuất trần riêng theo mode, không nới mặc định. Nếu Raw có token phi số, null hoặc định dạng đặc biệt, phải có parser được DATA duyệt. |
| [ReplayExecution.prepare_batch](../../src/api/replay_runtime.py) | So tên input với bundle.metadata.features **trước** transform, ép Raw thành float64. Prepared bọc TransformResult theo state. Sau đó buộc result.feature_names bằng tên input, dùng cùng tên cho FeatureBatch. | Không thể biểu diễn 9 → 71. So input với đúng contract của mode, đối chiếu output với contract Prepared, tạo batch theo tên output. Không tự gắn metadata để chứng minh nguồn Prepared. |
| [Bridge APP-INT-02](../../src/api/data_predictor_bridge.py) và [DATA-10](../../src/data/inference_transform.py) | Bridge riêng khóa Feature Fusion 1.0 và 16 float64, không phải đường prepare_batch. InferenceTransformer nhận state và kiểm model_feature_names theo schema. | Không chuyển CSV-derived qua bridge cũ. Cần DATA xác nhận transform có hỗ trợ đúng sơ đồ mới, không suy từ khả năng kiểm shape của DATA-10. |
| [AI input](../../src/models/feature_fusion_input.py), [experimental predictor](../../src/models/experimental_predictor.py), [loader](../../src/models/model_artifact.py) | FEATURE_NAMES cố định 16, axis_16, code 0–13, mapping 1.0. Predictor yêu cầu synthetic và state EXPERIMENTAL. Loader giới hạn manifest, schema, preprocessing format/version 2, training_source synthetic và training_evidence null. | Không thể chỉ đổi manifest hoặc khai dữ liệu thật là synthetic. AI phải duyệt loader và predictor tương ứng. Trùng số lớp không chứng minh cùng nhãn hoặc thứ tự. |
| [VerifiedReplayBundle](../../src/models/verified_replay_bundle.py) và [PredictorAdapter](../../src/api/predictor_integration.py) | Bundle xác minh fingerprint trong verified_batch. Adapter kiểm metadata, tên, thứ tự, kiểu scalar, độ rộng theo features, nhãn và confidence. | Có thể tái sử dụng nguyên tắc kiểm tra. Pin hiện tại không mô tả riêng hai schema, release và split. Cần liên kết các digest trước khi gọi adapter. Dtype wire và kiểu scalar Python phải được ánh xạ tường minh. |
| [Inference](../../src/api/inference.py), [AlertPolicy](../../src/alerts/rules.py) | APP chuẩn bị event, áp policy độc lập. | Xác nhận policy khớp model/version và nhãn. Không lấy xác suất lớn nhất làm confidence khi chưa calibration, không suy severity hoặc anomaly từ nhãn. |
| [ReplayRepository](../../src/database/replay_repository.py) và [EventRepository](../../src/database/repository.py) | provenance_json, payload CSV, row mapping, tiến độ và ghi event theo transaction. Khi COMPLETED xóa payload. | Không có căn cứ phải đổi schema SQLite chỉ vì số chiều. Phải review khả năng round-trip identity mới, phân biệt replay cũ, bảo mật payload còn lại khi chưa hoàn tất. |
| [Streamlit](../../src/app/main.py), [metrics](../../src/app/dashboard_metrics.py), [history](../../src/app/history.py), [alerts](../../src/app/alerts.py), [event table](../../src/app/event_table.py) | Trang persisted đọc summary và events, hiển thị theo source và details. | Giữ navigation và MOCK/DEMO. Source do người gọi khai không chứng minh provenance. Không tính tổng DB từ một trang, không coi alert là tấn công đã xác nhận. |
| [ZIP adapter](../../tests/api/ai_handoff.py), [gate PR #36](../../scripts/Verify-AppAiHandoff.ps1) | Digest cố định, 14 entry, hai CSV 1024 × 16, probe và oracle theo gói cũ. | Gate hiện tại chỉ dùng regression legacy. Cần gate CSV-derived riêng sau review, không thay pin cũ hay tự chấp nhận schema theo nội dung ZIP. |

## Điều kiện cho dữ liệu thật và thiết kế APP đề xuất

1. **DATA** cung cấp bằng chứng sequence, liên hệ nguồn và quy tắc thứ tự, xử lý trùng thời gian, khoảng trống, overlap và biên shard. Owner phê duyệt temporal split trước khi tạo partition. Không suy thời gian từ filename, index hoặc thứ tự đọc. Nếu chưa đủ, dừng ở kiểm tra tài liệu.
2. **DATA + AI** chốt Raw Contract, Model Feature Contract và label mapping, xác nhận giới hạn leakage. Sau phê duyệt split, DATA bàn giao state TRAIN_ONLY gắn Train fingerprint. Không fit từ Validation, Test hoặc CSV upload. TRAIN_ONLY mô tả nguồn fit, execution_mode vẫn EXPERIMENTAL.
3. **AI** cần quyền train riêng trước mọi training dữ liệu thật. Bàn giao XGBoost experimental có loader an toàn và oracle độc lập với đường dự đoán APP. Không mặc định XGBoost là model chính thức. [Checklist bàn giao](APP_MODEL_HANDOFF_CHECKLIST.md) quy định hồ sơ và tiêu chí từ chối.
4. **APP** sau review chung mới thiết kế profile song song trong server config, với định danh và phiên bản riêng được pin. Không tự nhận diện profile theo số cột. Chưa quyết định route hay field mới. Giữ nguyên [APP-12.2](APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md). Nếu hợp đồng không biểu diễn được hai schema hoặc không đủ giới hạn, chặn tích hợp và xin duyệt thay đổi trước khi code.
5. **Luồng tương lai**: xác minh gói trước load → kiểm CSV theo mode → pin identity khi tạo replay → khôi phục và xác minh trước mọi batch/retry → Raw transform đúng một lần hoặc Prepared đã được chứng thực đi thẳng → PredictorAdapter → AlertPolicy → chuẩn bị event trong cùng verified_batch đồng bộ → thoát guard thành công → commit SQLite nguyên tử theo lô → Dashboard. Không giữ guard qua await hoặc đổi thread.

## Demo tối thiểu sau khi đủ điều kiện

**Chưa chạy và chưa thể chạy trên HEAD hiện tại.** Chỉ dùng fixture đã được phép công bố, không đưa CSV riêng tư lên UI. Dùng [hướng dẫn hai tiến trình](APP_LOCAL_DEMO_GUIDE.md) làm mẫu vận hành, bỏ bước sinh model. Không dùng script legacy để load profile mới.

1. Ghi SHA sạch, môi trường, digest từ kênh độc lập và quyết định cho phép demo. Kiểm tĩnh, chạy parity offline trước. Dùng DB tạm rỗng, host loopback, hai cổng trống, bearer dùng một lần và runtime được cấu hình rõ ràng. Chỉ API giữ đường dẫn bundle. Xác nhận GET /health và summary rỗng, kiểm riêng replay sẵn sàng.
2. Sau khi chốt wire contract, dùng client gửi hai CSV ghép theo thứ tự hàng với hai khóa riêng. Các route đối chiếu hiện có là POST /experimental/replays, POST /experimental/replays/{replay_id}/batches và GET /experimental/replays/{replay_id}. Không gửi Prepared vào profile 16. Giới hạn lô 256, kiểm status, next_row và event ID sau mỗi lô.
3. Đối chiếu theo [ma trận nghiệm thu](APP_MODEL_HANDOFF_CHECKLIST.md). Với N hàng mỗi mode, DB trống và hai replay hoàn tất phải có 2N event phân biệt, kể cả hàng trùng. Alerts theo policy, không mặc định số lượng từ demo PR #36. Xem chi tiết cùng ID trên History, Alerts nếu rule khớp, và đối chiếu Overview với SQL.
4. Dừng cả hai tiến trình, khởi động lại cùng DB và bundle. Retry đúng range, so ID, timestamp, counters, không thêm event. Lưu bằng chứng đã bỏ token, không lưu payload. Demo localhost và kiểm thử trong tiến trình là hai loại bằng chứng riêng.
5. **Rollback** nếu có sai lệch: dừng gửi batch, đọc status và lưu bằng chứng không nhạy cảm. Không retry mù, không sửa pin hoặc xóa prefix. Chỉ resume PARTIAL với bundle gốc và range được phép. FAILED cần quyết định xử lý riêng. Tắt profile mới, trả cấu hình về bản đã duyệt hoặc để replay unavailable. Không chuyển replay CSV-derived sang model cũ. Xác minh API đọc, tách DB demo, đóng handle và chỉ dọn tài nguyên tạm của lượt chạy sau khi giữ bằng chứng cần thiết.

Chỉ xem xét nghiệm thu kỹ thuật cho đúng bundle khi toàn bộ điều kiện bắt buộc đạt trên cùng revision. Việc mở gate dự án cần quyết định riêng.
