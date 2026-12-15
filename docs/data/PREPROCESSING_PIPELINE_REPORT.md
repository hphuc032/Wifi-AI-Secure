# DATA-07 Preprocessing Pipeline và Transform API

DATA-07 hoàn thiện API và kiểm thử độc lập. DATA-06 vẫn chờ bằng chứng
để chia dữ liệu theo capture. Trạng thái G2 Dataset Ready chưa đạt.

## Fit, transform và chất lượng

`DataPreprocessor` nhận các feature theo đúng thứ tự từ `FeatureSchema`.
Có thể dùng ordered mappings, DataFrame-like có `columns` và `itertuples`,
hoặc NumPy matrix 2D kèm `feature_names`. Với CSV và PKL, dùng loader
và `clean_batch` trước khi đưa feature vào API. Không truyền cột nhãn
trong X. `transform_records` giữ đồng bộ feature, mã nhãn, nhãn gốc và
provenance của các bản ghi đã clean.

| Bước | Hành vi |
| --- | --- |
| Fit | Chỉ chấp nhận `split="train"`, chỉ fit một lần. Người gọi chịu trách nhiệm cung cấp tập Train độc lập. |
| Imputation | Mean, median hoặc constant. Mean và median cần ít nhất một giá trị số hợp lệ cho từng feature. |
| Dữ liệu không hợp lệ | `None` là missing. NaN là missing theo mặc định, có thể đổi qua `nan_as_missing`. Vô cực, chuỗi sai kiểu và bool trong cột số bị từ chối mặc định. `invalid_values="impute"` ghi số lỗi rồi thay bằng giá trị đã fit cho cột số hoặc category null cho cột phân loại. |
| Scaling | `none`, `standard` hoặc `min_max`. Cả hai dùng Train sau imputation. Standard dùng độ lệch chuẩn quần thể. Min–max giữ giá trị ngoài [0, 1] nếu input vượt khoảng Train. Scale bằng 0 hoặc nhỏ hơn hay bằng `scale_floor` dùng mẫu số 1. |
| Categorical | Ordinal hoặc one-hot, thứ tự category xác định từ Train và giữ slot null. Category lạ báo lỗi hoặc dùng mã −1/toàn 0 tùy encoding khi chọn `ignore`. Cả 16 feature Zenodo v1 dùng numeric. |
| Báo cáo | Batch thành công trả input/output rows và số missing, NaN, invalid, numeric imputation và unknown categories theo feature. Sai schema hoặc cấu hình strict thất bại với lỗi rõ ràng. Giữ nguyên duplicate và thứ tự dòng. |

`transform_batches` đọc từng batch và dùng cùng state cho mọi batch.
Dùng `fit` theo luồng cho dữ liệu lớn, rồi mở lại luồng Train khi cần
transform. Median chính xác lưu các giá trị số của Train. `fit_transform`
đệm input để hỗ trợ iterator chỉ đọc một lần.

## Nhà phát hành state và tính tái lập

JSON format 2 chứa schema, phiên bản dữ liệu và mapping, thứ tự feature,
config, imputation/scaling đã fit, category encoder và fit metadata. SHA-256
được tính từ tên feature theo thứ tự và các dòng Train sau chuẩn hóa
missing/invalid, trước imputation. Fingerprint xác định input của lần fit,
còn xác minh capture và tính độc lập của split thuộc DATA-06. Khi load,
truyền `expected_schema` để phát hiện thay đổi kể cả phiên bản mapping.
State format 1 hợp lệ vẫn load với phạm vi fit `LEGACY_UNRECORDED`.

| Loại | Kết quả |
| --- | --- |
| Synthetic | Baseline 80 test. Test mới kiểm tra bất biến state sau các giá trị cực trị từ Validation, Test và inference, chất lượng dữ liệu, thứ tự schema, batch và JSON. |
| PKL thật | Đọc an toàn block 0 của `50_4_attack.pkl`, `100_4_attack.pkl`, `200_4_attack.pkl`. Mỗi block giữ 16 feature, nhãn và provenance. Reload và đổi batch size cho kết quả giống nhau. |
| State thử nghiệm | `preprocessing_state.experimental.json` fit đúng 50 dòng của block 0 trong `data_blocks_w_50_rows/50_4_attack.pkl`. Các block khác chỉ dùng thử transform. Các block có thể chồng lấn. |
| State chính thức | Chờ manifest Train có kiểm tra leakage và xác minh provenance. |

Xem [ví dụ dành cho AI](PREPROCESSING_AI_INTEGRATION.md) và log trong
`data/processed/awid3_feature_fusion/preprocessing_tests.log`.

## Đo batch trên fixture tổng hợp

Trên Python 3.14.2, transform theo luồng 100.000 dòng × 16 feature
mất 1,355 giây với batch 256 và 1,529 giây với batch 4.096. Đỉnh bộ nhớ
Python do `tracemalloc` đo trong lượt riêng lần lượt là 0,30 và 4,55 MiB.
Phép đo chỉ tính transform, không tính đọc PKL, fit hay bộ nhớ toàn tiến
trình. Test đối chiếu kết quả qua nhiều kích thước batch.
