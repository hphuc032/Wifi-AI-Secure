# Bàn giao dữ liệu cho Quốc Đạt

## Gói nghiên cứu dẫn xuất AWID3

Quốc Đạt có thể dùng [báo cáo thực nghiệm](REAL_DATA_PROFILING_REPORT.md) và
[adapter PKL](../../src/data/pickle_loader.py) để thử nghiệm tích hợp với từng
kích thước block. Vị trí cột giữ theo thứ tự nguồn. Giữ provenance tệp, block
và dòng khi thiết kế split. Cần kiểm soát các cửa sổ chồng lấn trước khi dùng
điểm đánh giá để ra quyết định. Thông tin G1 cho AWID3 CSV chính thức ở dưới.

Dùng `data/processed/awid3_feature_fusion/feature_mapping.json` bản 1.0
cho vector `feature_00` đến `feature_15` theo thứ tự tăng dần. `axis_16`
được tách riêng, mã nhãn `0–13` và tên lớp nằm trong JSON. Semantics từng
feature vẫn chưa xác minh. Adapter có thể giữ đường dẫn PKL tương đối,
chỉ số block từ 0, vị trí dòng trong block và phiên bản mapping xuyên
qua cleaning và transform. Các trường capture/session/offset gốc là
`null` và có trạng thái `UNRESOLVED`.

Chưa có split an toàn để bàn giao. Audit trên phương án thử cố ý trùng
và chồng lấn đã trả `REJECTED`. Split theo capture vẫn `BLOCKED`.
Xem [mapping](FEATURE_MAPPING_REPORT.md) và [provenance](CAPTURE_PROVENANCE_REPORT.md).

DATA-07 bàn giao API load state, batch transform, thứ tự feature, nhãn gốc,
nhãn mã hóa và provenance. Có thể thử ngay với state ghi `EXPERIMENTAL`.
Để triển khai Predictor chính thức, dùng state fit trên Train của manifest
đã được duyệt và kiểm tra thứ tự feature từ metadata model.
[Ví dụ tích hợp DATA-07](PREPROCESSING_AI_INTEGRATION.md)

Với input inference mới, DATA-10 cung cấp `InferenceTransformer` để
kiểm tra state và thứ tự feature của model trước khi trả `TransformResult`
cho bridge hiện có. Dùng mode `technical` cho state Zenodo thử nghiệm.
[Hợp đồng input DATA-10](DATA10_INPUT_VALIDATION_REPORT.md)

### DATA-06 Split manifest

Zenodo `zenodo_v1`, mapping `1.0`, feature theo thứ tự
`feature_00`–`feature_15`. Mã nhãn và tên lớp nằm trong
`feature_mapping.json`. Manifest `data/processed/awid3_feature_fusion/split_manifest.json`
có seed 42, tỷ lệ yêu cầu 70/15/15, strategy và grouping field null,
Train/Validation/Test rỗng. Class counts theo view nằm trong
`release_views[].class_distribution`. Dataset fingerprint là
`5874c6f0c8fa6e6f22bb4cacc5bf0f3e59afc71a9485985034e2ab901a7aa9be`.
Audit và state chính thức `BLOCKED`. [Báo cáo DATA-06](DATA_SPLIT_REPORT.md)

Khi có manifest chính thức đạt audit, dùng API sau để đọc và transform
từng partition. Test chỉ dùng cho đánh giá cuối.

```python
from src.data.feature_mapping import FeatureMapping
from src.data.splitter import load_manifest
from src.data.split_preprocessing import load_train_state, read_pkl_partition, transform_partition

manifest = load_manifest(artifact_dir / "split_manifest.json")
mapping = FeatureMapping.load(artifact_dir / "feature_mapping.json")
processor = load_train_state(artifact_dir, manifest, mapping)

def batches(split):
    blocks = read_pkl_partition(dataset_root, manifest, mapping, split)
    for block in transform_partition(artifact_dir, manifest, mapping, blocks, split):
        yield block.features.matrix, block.labels

# AI consumer gọi batches("train") để huấn luyện và batches("validation") để tuning.
# Sau khi chốt model, dùng batches("test") cho đánh giá cuối.
```

**Chỉ kiểm thử tích hợp, không dùng đánh giá model chính thức.**
Hiện có thể nạp `preprocessing_state.experimental.json` với
`expected_schema=mapping.to_schema()`, đọc một block bằng
`iter_pickle_batches`, chạy `clean_batch` rồi gọi
`experimental_processor.transform_records(cleaned)`. Không gán các
block thử nghiệm thành Train/Validation/Test. [Ví dụ xử lý PKL](PREPROCESSING_AI_INTEGRATION.md)

## AWID3 CSV chính thức

| Hạng mục | Trạng thái |
| --- | --- |
| Nguồn | AWID3 CSV, University of the Aegean. Nhà phát hành công bố 253 feature và một trường nhãn. Xem [khảo sát](AWID3_SURVEY.md). |
| Gói nhóm sử dụng | Chưa có gói địa phương để xác minh phiên bản, SHA-256, điều khoản và cây thư mục. |
| Schema và nhãn | Chưa xác minh header, thứ tự, kiểu thực tế, tên cột nhãn, giá trị nhãn và số lớp. |
| Chất lượng | Chưa đo missing, duplicate, cột hằng, phân bố lớp và mức mất cân bằng trên AWID3 thật. |
| Quyết định AI | Giữ số chiều và số lớp theo schema đã xác minh. Review dấu vết capture và định danh trước khi chọn feature. |

Khi có gói được duyệt, giải nén vào thư mục local giữ nguyên cấu trúc. Chạy inventory, xử lý lỗi đọc, rồi chạy profile. Dùng đường dẫn tương đối và SHA-256 trong inventory để truy nguyên dữ liệu. Đọc `schema_groups` để xem khác biệt header, `files[].columns` và `label_totals` để rà soát kiểu và nhãn ứng viên. Thống nhất schema, ánh xạ nhãn và chiến lược split trước khi huấn luyện với dữ liệu thật.

Trong lúc chờ dữ liệu, dùng fixture tổng hợp theo hợp đồng để kiểm tra đường tích hợp. Xem [cách chạy](../../src/data/README.md) và [kiểm soát rò rỉ](DATA_LEAKAGE_PREVENTION.md).

## API dành cho tích hợp bằng fixture

Dùng loader để lấy batch có provenance, cleaning để lấy feature và nhãn tách riêng, rồi fit preprocessor trên Train đã được cung cấp. Validation và Test chỉ gọi transform. `feature_names` của kết quả là thứ tự ma trận đầu vào cho model. Xem [schema](FEATURE_SCHEMA.md) và [thiết kế preprocessing](PREPROCESSING_DESIGN.md). Các minh họa là synthetic, schema chính thức và split vẫn đang chờ dữ liệu thật.

## G2-01 sau APP-12.2 — chỉ bàn giao bằng chứng experimental

[Hướng dẫn chạy](G2_01_RECONSTRUCTION.md) và [kết quả tham chiếu](G2_01_EVIDENCE.json). Quốc Đạt chạy trên bản sao Deauth đúng inventory cũ, trả SHA commit và report.json. Không gửi records.jsonl.gz. Giữ riêng archive mới, cung cấp inventory và checksum mới cho Phúc trước khi thay pin. Tiến Đạt giữ replay experimental, không đưa 254 cột qua mapping Zenodo.

| Điều kiện G2 | Quyết định |
|---|---|
| 1–2. Nguồn, version và SHA | Đã định danh Zenodo v1 và kiểm ba PKL. Chưa xác minh toàn bộ nguồn CSV dùng tạo PKL |
| 3–4. Schema và nhãn | Mapping 1.0 và 14 lớp giới hạn ở Zenodo. Chưa có semantics theo trục và đối chứng nhãn CSV |
| 5–6. Lineage và chiến lược | Thiếu capture/session và duyệt nhóm cho bản nguồn xác thực |
| 7–8. Leakage và manifest | Test DATA-08 phát hiện lỗi cố ý. Chưa có partition chính thức để audit hoặc tái lập |
| 9–11. Train-only, transform và checksum | Chưa tạo state Train, transform Valid/Test hoặc bộ artifact chính thức có checksum |
| 12. Interface | Chỉ fixture và experimental. Chưa cấp X/y train, validation, test. Không dùng Test để tuning |

G2 BLOCKED. Phúc cần xác nhận serializer, tham số, manifest dòng và liên kết capture độc lập trước khi bàn giao dataset.

## G2 · 2026-12-14

[Đối chiếu G2-02 đến G2-07](DATA_G2_AUDIT_REPORT.md) xác nhận một thành phần overlap Deauth, 0 nhóm nguồn độc lập đã xác minh. G2 BLOCKED. AI chỉ dùng Zenodo v1 ở chế độ EXPERIMENTAL. Chưa có manifest phát hành, thứ tự feature/class chính thức hoặc state TRAIN_ONLY để huấn luyện.
