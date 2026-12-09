# Gói review S0 — DATA, AI và APP

Snapshot review dùng develop `4459339`, AI-11 design `3e63ac1` (gồm AI-10 `683eb2b`) và DATA #4 `5008166`. S0 đang chờ cả ba thành viên xác nhận. Các đề xuất dưới đây cần được duyệt trước khi cập nhật shared contract.

**Người phụ trách:** DATA là Hoàng Phúc, AI là Quốc Đạt, APP là Tiến Đạt. Chủ mục chuẩn bị bằng chứng, cả ba xác nhận các quyết định xuyên module.

## Bằng chứng kiểm thử kết hợp

Hai snapshot tạm được dựng từ merge-tree sạch và chạy `pytest tests -q -p no:cacheprovider` trên cùng Python 3.11.9. APP + AI, tree `4484c61e787633a50273bf6d32e330427d5e009a`, đạt 268 tests (224 APP + 44 AI). DATA + APP + AI, tree `c6cd1c5fe12b81a705830d98c8edffbb735aeeec`, đạt 318 tests (thêm 50 DATA). Mỗi lượt có 148 subtests, exit 0 và hai cảnh báo deprecation từ OpenTelemetry và Starlette TestClient.

`pip check` báo không có broken requirements. Imports từ `src.data`, `src.models`, `src.api` và `src.app` cùng resolve vào snapshot. Môi trường đã dùng FastAPI 0.165.0, Streamlit 1.67.0, Pydantic 2.14.4, pandas 3.1.1, NumPy 2.4.6, SciPy 1.16.3, scikit-learn 1.7.2, XGBoost 3.1.3, PyTorch 2.8.0 CPU và pytest 9.2.0.

Probe synthetic tạm fit DATA preprocessor trên bốn hàng Train, transform hai hàng Validation, chạy RF prototype qua adapter test riêng và round-trip 2/2 record qua API/SQLite. Đổi thứ tự cột bị từ chối, confidence vắng, state preprocessor giữ nguyên khi transform. Đây là kiểm tra nối ranh giới bằng fixture. APP inference route, bundle và preprocessor AWID3 thật vẫn chưa được nghiệm thu.

| Mục | Contract hiện hành | DATA | AI | APP | Tương thích / còn mở | Đề xuất, chủ quyết định và bằng chứng nghiệm thu |
|---|---|---|---|---|---|---|
| 1. Python/dependencies | WORK_PLAN yêu cầu thống nhất runtime; contract không pin stack chung | Loader/preprocessor dùng thư viện chuẩn | sklearn, XGBoost, PyTorch CPU, NumPy/SciPy | requirements-app pin FastAPI/Streamlit/pandas và test stack | Có thể cùng import và chạy tests trên 3.11.9; lock dùng chung chưa chốt | Cả ba chốt Python 3.11.9, cách cài stack và pin transitive cần thiết. Bằng chứng môi trường sạch, dependency check và suite kết hợp |
| 2. Raw/transformed | DATA bàn giao transformation tái lập và numeric X | Cleaning trả mapping, preprocessor đã fit trả matrix | Model nhận numeric X đã transform | APP-10 nhận FeatureBatch đã transform | Nối được qua hai bước; chưa có raw ingestion route | DATA + AI + APP duyệt một raw entry point và một transformed entry point. Test raw transform đúng một lần, transformed không transform, inference không fit |
| 3. Feature order/dtype | Các split cùng thứ tự; từ chối feature thiếu/thừa | Schema kiểm thứ tự, transform trả tên đầu ra và Python float | Schema động và kiểm tra chiều, số hữu hạn | APP-10 kiểm names/order/dtype/version | Python float thử được; dtype và schema version AWID3 còn mở | DATA công bố schema đầu ra gồm tên, thứ tự, dtype, width và version. AI/APP thử swap, thiếu, thừa, NaN và mismatch |
| 4. Canonical labels | Mapping có tài liệu; prediction dùng nhãn canonical | Mapping label → ID có JSON round-trip; fixture | Dùng nhãn chuỗi và class order | APP-10 kiểm membership; APP-09 có nhãn mock riêng | Cùng biểu diễn bằng chuỗi ở ranh giới; canonical order AWID3 chưa chốt | DATA + AI duyệt mapping label/ID và thứ tự, APP kiểm round-trip với thứ tự khác alphabet |
| 5. Normal label | Contract minh họa NORMAL; không xác nhận giá trị AWID3 | Chưa xác minh nhãn Normal thực tế | Nhận normal_label qua config | Policy nhận labels từ metadata | Có chỗ inject; chưa có giá trị nguồn được duyệt | DATA xác minh label theo inventory, AI/APP dùng metadata. Test Normal ở vị trí khác 0 và từ chối mapping thiếu Normal |
| 6. Predictor interface | Một prediction record trên mỗi hàng | Bàn giao matrix, không sinh prediction | Adapter prototype trả labels/scores; AI-11 là thiết kế | APP-10 yêu cầu metadata + predict(FeatureMatrix) | Khớp shape dự kiến; chưa có wrapper thật | AI + APP duyệt kiểu batch/record, empty batch, hàng trùng, thứ tự và cardinality |
| 7. PredictionRecord | Canonical label, model/version, confidence tùy chọn và anomaly riêng | Cung cấp nguồn mapping | Tách probability, anomaly và provenance trong báo cáo | Pydantic schema hiện có | Khớp ở mức thiết kế và adapter synthetic | AI + APP duyệt record và negative tests cho nhãn/version/kiểu sai |
| 8. DetectionEvent | APP tạo ID/timestamp, source, alert, details | Offline provenance để tham chiếu | Không tạo event | API/SQLite, UTC, truy xuất theo ID; chưa có top-level anomaly | Model/version và confidence round-trip; dot segments lỗi | APP fix ID policy, chốt source và event mapping. Test POST → GET với ID thường, dot segments, UTC và missing confidence |
| 9. Confidence | Tùy chọn và cần calibration để sử dụng như confidence | Không sinh confidence | Probability chưa hiệu chuẩn | Có nullable field, adapter kiểm calibration flag | Omit/null dùng được; cách serialization chuẩn còn mở | AI + APP thống nhất omit hoặc null; test không tự điền từ raw probability/anomaly |
| 10. Anomaly score | Trường riêng, ghi hướng/miền | Có thể bàn giao preprocessor riêng cho Normal-only | IF dùng âm score_samples, cao hơn là bất thường | PredictionRecord nhận; DetectionEvent chưa có field | Điểm tách riêng ở prediction; persistence còn mở | AI + APP duyệt lưu trong details hay field mới; kiểm round-trip score, hướng và model version |
| 11. Comparator | Alert policy thuộc APP, comparator chưa chốt | Cung cấp Normal mapping | AI-09 dùng score > threshold | Rule APP hỗ trợ inclusive | Khác nhau tại điểm bằng ngưỡng | AI + APP đăng ký comparator cùng policy version; test ngay dưới, đúng bằng và ngay trên ngưỡng |
| 12. Provenance | Model/version và DATA metadata | Source/schema/config/state JSON | Git SHA, schema, seed, config, metrics; manifest đề xuất | Event lưu model/version; APP-10 kiểm schema/preprocessing versions | Các khóa cơ bản có; liên kết bundle và policy còn mở | DATA + AI + APP chốt version/digest và truy ngược một event đến artifact, fitted transform, config, split và rule |
| 13. Error handling | Từ chối input sai, giữ contract | Loader/schema/preprocessor raise lỗi | Validate split/schema/fitted state | Kiểm input/output/version; API map lỗi event | Từ chối đều có; mã lỗi Predictor runtime chưa thống nhất | APP + AI chốt error schema, cách phân biệt validation và unavailable; test lỗi rõ ràng, không silent fallback |
| 14. Mock/trained | Dữ liệu và nguồn phải minh bạch | Fixture schema đánh dấu chưa verified | Metadata synthetic và model kind | Mock có source/label riêng, preparation inject tường minh | Fixture nhận diện rõ; runtime model thật chưa nối | APP + AI thống nhất mode, version và source. Test smoke UI/API và lỗi model thật không trở về mock |
| 15. Artifact handoff | Fitted preprocessor và ordered features bàn giao cùng metadata, artifact tuân thủ repo policy | Save/load JSON format v1 trên fixture | AI-11 đề xuất manifest, chưa có deployment bundle | Adapter nhận metadata, chưa có loader thật | Có thể kiểm schema; format/trust/storage chung chưa duyệt | DATA + AI + APP chốt registry, origin/approval và checksum. Test artifact nhỏ tạm, parity và reject version/digest lỗi trước load |

## DATA #4 — readiness

- **Đã có implementation:** CSV loader, inventory/profiling, cleaning, raw feature schema, thứ tự cột và encode label, preprocessing tích lũy state từ dữ liệu được cấp cho fit. Transform trả tên feature, thứ tự và kiểu float, hỗ trợ mean/median/constant, scale và categorical encoding. JSON có format version, schema, cấu hình và state, kiểm tra schema kỳ vọng lúc load.
- **Đã có bằng chứng synthetic:** Kiểm tra state không đổi khi transform, imputation/category từ Train và save/load parity. Tên feature sau one-hot sinh từ state đã fit. Chưa có bộ preprocessor, metadata và schema được nghiệm thu để APP/AI dùng với AWID3.
- **Chờ bằng chứng AWID3:** Gói CSV và điều khoản truy cập, inventory/header/dtype thực tế, chính sách missing và nonfinite được duyệt, mapping/Normal đã kiểm chứng, danh sách cột loại cùng lý do, split manifest theo capture/session/time nếu khả thi, kiểm tra duplicate/overlap và fitted preprocessor có provenance. API fit nhận các dòng caller cung cấp; phải dùng manifest và log để chứng minh các dòng đó đúng là Train.
- **Review status:** Approval cũ gắn với `82fd45c`, HEAD hiện là `5008166`. Audit này chỉ đọc.

## Checklist AWID3 cho AI-05/06

- [ ] Hoàng Phúc xác minh quyền dùng gói CSV, phiên bản/phạm vi file, checksum và provenance; giữ raw ngoài Git.
- [ ] Hoàng Phúc + Quốc Đạt kiểm header/dtype, trường nhãn và phân bố, loại cột định danh/capture có nguy cơ leakage, chốt mapping canonical và Normal có bằng chứng.
- [ ] G1: chốt raw/transformed schema, thứ tự/dtype, quy tắc missing/unknown; chạy AI-05 shape/order smoke trên đầu vào được phép.
- [ ] G2: duyệt split manifest và seed, lưu IDs/hash theo split, audit duplicate/group/time leakage; fit preprocessor chỉ trên Train, ghi version/digest và kiểm transform parity trên Validation.
- [ ] Quốc Đạt chốt RF config/seed, metrics, Validation protocol và FPR budget cùng nhóm. Chạy AI-06 với Train/Validation sau khi có handoff và bằng chứng Gate; giữ Test cô lập cho đánh giá cuối đã duyệt.
- [ ] Tiến Đạt xác nhận event ID policy, nguồn event, comparator và cách lưu provenance. Cả ba review các mục S0/G0 còn mở trước tích hợp Predictor thật.
