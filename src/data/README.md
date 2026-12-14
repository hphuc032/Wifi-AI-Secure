# Data pipeline — Hoàng Phúc

Implement AWID3 inventory, loading, validation, cleaning, preprocessing and reproducible splitting here. See [interface contract](../../docs/INTERFACE_CONTRACT.md) and [work plan](../../docs/WORK_PLAN.md).

Do not commit raw AWID3 files. Add tests under `tests/data/` and document verified label/feature names.

From the repository root, run `python -m src.data.cli inventory --help` or
`python -m src.data.cli profile --help`. The CSV commands use Python 3.11+
and the standard library. Install pytest in a development environment for tests.
Output JSON goes to stdout by default. `--output` creates a new file outside
the input directory. Exit status 1 indicates at least one read/row issue or
no CSVs. Exit status 2 indicates invalid arguments or an input/output error.

See the [inventory](../../docs/data/DATA_INVENTORY.md) and
[quality report](../../docs/data/DATA_QUALITY_REPORT.md) for usage and verification status.

## Run against the approved AWID3 CSV package

Extract the approved archive into `data/raw/awid3/`, or use a private
directory outside the checkout and pass its path using `--dataset-path`.
Keep the archive and its usage terms locally. Before copying data into an
existing checkout, add `/data/raw/` and `/data/processed/` to
`.git/info/exclude` and verify with `git check-ignore`. These are local
rules pending agreement on the shared Git ignore policy.

From the repository root in PowerShell:

```powershell
New-Item -ItemType Directory -Force data/processed/awid3 | Out-Null
$awidRelease = Read-Host 'Approved AWID3 package identifier'
python -m src.data.cli inventory --dataset-path data/raw/awid3 --source AWID3-CSV --version $awidRelease --output data/processed/awid3/inventory.json
if ($LASTEXITCODE -eq 0) {
    python -m src.data.cli profile --dataset-path data/raw/awid3 --source AWID3-CSV --version $awidRelease --output data/processed/awid3/quality_report.json
}
```

Review file errors and malformed row counts before trusting the reports.
Keep default timings for performance assessment. Add `--omit-timing` for
byte-stable output on the same input and settings. Choose a fresh name for
a rerun. Record available scratch disk before profiling a large release.

## Loader, cleaning and preprocessing foundation

Use the Python APIs with synthetic CSVs until the approved AWID3 files
are available. Inventory and profile commands retain their existing interface.

- [Strict CSV loader](../../docs/data/DATA_LOADER.md)
- [Batch cleaning](../../docs/data/DATA_CLEANING.md)
- [Versioned feature schema](../../docs/data/FEATURE_SCHEMA.md)
- [Train-only preprocessing foundation](../../docs/data/PREPROCESSING_DESIGN.md)

## Gói PKL dẫn xuất từ AWID3

Gói Zenodo v1 chứa mảng block số thuộc nghiên cứu của Şolpan và cộng sự.
Xem [kết quả thực nghiệm](../../docs/data/REAL_DATA_PROFILING_REPORT.md) để biết danh tính gói, vị trí nhãn và giới hạn sử dụng.
Giữ ZIP và dữ liệu đã giải nén ngoài cây mã nguồn. Các lệnh đọc opcode protocol 4
với giới hạn kích thước file và số phần tử, không nạp object bằng `pickle.load`.
Profiling PKL cần NumPy. Inventory và đường chạy CSV hiện có dùng thư viện chuẩn.

```powershell
# $dataset và $archive trỏ tới thư mục nguồn và ZIP đã được xác nhận.
$out = 'data/processed/awid3_feature_fusion'
New-Item -ItemType Directory -Force $out | Out-Null
python -m src.data.cli inventory --format pkl --dataset-path $dataset --archive $archive --source https://doi.org/10.5281/zenodo.17406710 --version v1 --label-axis 16 --omit-timing --output "$out/inventory.json"
python -m src.data.cli profile --format pkl --dataset-path $dataset --source https://doi.org/10.5281/zenodo.17406710 --version v1 --label-axis 16 --omit-timing --output "$out/quality_report.json"
```

`--label-axis` nhận vị trí từ 0 do người chạy xác lập theo nguồn và dữ liệu.
CLI yêu cầu đường dẫn output mới. Có thể đặt `--scratch-dir` cho cơ sở
dữ liệu SQLite tạm tại ổ đĩa còn dung lượng. Tham số scratch dùng cho profile.

`src.data.pickle_loader.iter_pickle_batches` nhận một file hoặc một thư mục block
và `FeatureSchema` khai báo cột vị trí theo thứ tự gốc. Đưa các batch vào
`clean_batch` để nhận feature và nhãn riêng. Provenance gồm file tương đối,
dòng trong file, thứ tự block và vị trí trong block. Dùng checksum trong inventory
để truy nguyên file. Với mô hình chuỗi, dùng tọa độ block để giữ ranh giới mẫu.

## Feature Mapping và Capture Provenance cho Zenodo v1

```powershell
$out = 'data/processed/awid3_feature_fusion'
python -m src.data.feature_mapping "$out/inventory.json" "$out/quality_report.json" "$out/feature_mapping.json"
python -m src.data.capture_provenance $dataset "$out/inventory.json" "$out/provenance_report.json"
python -m src.data.leakage_audit $dataset "$out/feature_mapping.json" $assignments "$out/leakage_audit.json" --minimum-overlap 25
```

Các lệnh tạo báo cáo mới và yêu cầu đường dẫn output chưa tồn tại.
`$assignments` là đường dẫn tới JSON array với `source_file` tương đối
theo thư mục dataset, `block_index` từ 0 và `split` là `train`,
`validation` hoặc `test`. Audit trả mã 1 khi split bị từ chối hoặc bị
chặn. Tool so chuỗi và audit dùng NumPy, hỗ trợ `--scratch-dir` cho dữ
liệu tạm và giữ các file nguồn nguyên vẹn.

Dùng `FeatureMapping.load(path).to_schema()` để tạo schema theo phiên
bản mapping. Truyền mapping cùng `dataset_root` vào
`iter_pickle_batches(group_path, schema, mapping=mapping, dataset_root=root)`.
Sau cleaning, `DataPreprocessor.transform_records` trả feature, nhãn đã
mã hóa và provenance riêng theo cùng thứ tự dòng. `provenance.block`
giữ chỉ số block từ 0 và các trường nguồn chưa xác minh. API PKL vị trí
cũ vẫn nhận `axis_XX` khi không truyền mapping.

Xem [Feature Mapping](../../docs/data/FEATURE_MAPPING_REPORT.md) và
[Capture Provenance](../../docs/data/CAPTURE_PROVENANCE_REPORT.md).

## DATA-07 Preprocessing

Fit một lần trên Train, lưu state JSON format 2, rồi load với
`expected_schema` và dùng `transform`, `transform_records` hoặc
`transform_batches` cho Validation, Test và inference. API kiểm tra
tên, kiểu và thứ tự feature. Chọn cấu hình imputation, scaling và
categorical encoding theo schema.

Xem [báo cáo và chiến lược xử lý dữ liệu](../../docs/data/PREPROCESSING_PIPELINE_REPORT.md)
và [ví dụ Predictor cùng lệnh kiểm thử](../../docs/data/PREPROCESSING_AI_INTEGRATION.md).
State Zenodo đang bàn giao có phạm vi `EXPERIMENTAL`. State chính thức
và G2 chờ split DATA-06.

## DATA-06 Split và manifest

Tái lập kết luận dựa trên inventory, mapping, provenance và gói giải nén:

```powershell
$out = 'data/processed/awid3_feature_fusion'
python -m src.data.split_release $dataset $out "$out/split_manifest.new.json" "$out/split_leakage_report.new.json"
```

Thêm `--block-size 50`, `100` hoặc `200` để giới hạn phạm vi. Lệnh
tạo báo cáo `BLOCKED` và yêu cầu hai đường dẫn output mới. Với dataset có
lineage xác minh, dùng `DatasetSplitter`, `save_manifest` và
`fit_train_state` theo [chiến lược DATA-06](../../docs/data/DATA_SPLIT_STRATEGY.md).
Đặt `WIFI_ZENODO_ROOT` trước khi chạy `python -m pytest tests/data -v`
để bật smoke test trên PKL thật.

## DATA-11 Kiểm thử trường hợp biên

Xem [phạm vi kiểm thử, xử lý lỗi và lệnh tái lập](../../docs/data/DATA11_EDGE_CASE_TESTS.md)
cho loader CSV, schema, cleaning và preprocessing. Test OOD đo hành vi
transform trên đầu vào khác Train, không gán điểm hay nhãn OOD.

## DATA-10 Inference transform

Dùng `InferenceTransformer` với schema raw, state đã fit và thứ tự
feature đầu ra từ metadata của model. Gọi `transform`,
`transform_batches` hoặc `transform_records` rồi chuyển kết quả DATA
đã kiểm tra sang bridge hiện có.
[Ví dụ và hợp đồng DATA-10](../../docs/data/DATA10_INPUT_VALIDATION_REPORT.md)

## DATA-12 Raw-to-processed

```powershell
python -m src.data.cli pipeline --config configs/data/pipeline.example.json --dry-run
```

Điền đường dẫn và bản phát hành trong config trước khi chạy. Dùng
`inspect` để tạo inventory/profile khi chưa có schema, hoặc
`experimental` với schema và state đã fit cùng SHA-256. Output phải là
thư mục mới ngoài nguồn.
[Hướng dẫn DATA-12](../../docs/data/DATA12_REPRODUCIBLE_PIPELINE.md)

## G2-01 Deauth

Python 3.11+, chạy từ gốc repo với thư mục output mới ngoài repo.

```bash
python -m src.data.g2_pilot --handoff /path/handoff --pkl-root /path/zenodo --out /tmp/deauth-review
```

Thêm --csv-root trỏ đến cha của CSV để đối chiếu 33 file Deauth và xuất records.jsonl.gz. Đọc [hợp đồng](../../docs/data/G2_01_RECONSTRUCTION.md). Chỉ nhận output nếu exit 0, structural PASS và hash khớp outputs_sha256 trong report.json. Kiểm csv_local riêng. Không dùng kết quả làm split hoặc huấn luyện.

## G2 · 2026-12-14

[Đối chiếu G2-02 đến G2-07](../../docs/data/DATA_G2_AUDIT_REPORT.md) xác nhận một thành phần overlap Deauth, 0 nhóm nguồn độc lập đã xác minh. G2 BLOCKED. AI chỉ dùng Zenodo v1 ở chế độ EXPERIMENTAL. Chưa có manifest phát hành, thứ tự feature/class chính thức hoặc state TRAIN_ONLY để huấn luyện.
