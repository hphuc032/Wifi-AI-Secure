# DATA-10 Kiểm tra và transform input mới

DATA-10 đặt một bước kiểm tra giữa input mới và Predictor. Adapter tái
dùng `DataPreprocessor.load`, `transform`, `transform_batches` và
`transform_records` của DATA-07/11. Adapter giữ kiểu kết quả DATA hiện
hành và không gọi fit.

## Sử dụng

```python
from src.data.feature_mapping import FeatureMapping
from src.data.inference_transform import InferenceTransformer

mapping = FeatureMapping.load(mapping_path)
transformer = InferenceTransformer(
    state_path,
    expected_schema=mapping.to_schema(),
    model_feature_names=tuple(field.name for field in model_metadata.features),
    expected_state_sha256=state_sha256,  # Khi hợp đồng artifact cung cấp digest.
    mode="official",
)
for result in transformer.transform_batches(raw_rows, batch_size=256):
    # Giao result cho bridge đang dùng, ví dụ bridge.prepare(result).
    matrix, names, quality = result.matrix, result.feature_names, result.statistics
```

Dùng `transform` nếu cần toàn bộ ma trận. Với bản ghi đã clean có
nhãn, dùng `transform_records` để giữ mã nhãn, nhãn gốc và provenance.
Khi truyền sang bridge dùng `result.features` của kết quả có nhãn.

## Hợp đồng và lỗi

- Nhận iterable mapping có thứ tự, DataFrame-like với `columns` và
  `itertuples`, hoặc NumPy 2D với `feature_names` tường minh. Tên và
  thứ tự phải trùng schema. Với mảng, số cột kiểm tra cả khi không có
  dòng. Không tự suy ra cột hoặc sắp xếp lại.
- Loader kiểm tra cấu trúc JSON, định dạng state, schema và metadata
  mapping, config, tham số numeric, bảng category, thứ tự output và
  fit metadata. Nếu có SHA-256, nó được kiểm tra trên chính các byte sẽ
  được parse. Checksum dùng byte gốc của artifact, kể cả xuống dòng.
- Mode `official` yêu cầu `TRAIN_ONLY`. Người tích hợp phải cung cấp
  artifact đã được duyệt. Fit scope và checksum không tự chứng minh
  phê duyệt hoặc split hợp lệ. Mode `technical` cũng nhận
  `EXPERIMENTAL`. Adapter từ chối state `LEGACY_UNRECORDED` ở cả hai
  mode. API `DataPreprocessor.load` vẫn đọc state format 1 hợp lệ.
- Tên output phải khớp thứ tự model metadata, kể cả cột mở rộng
  one-hot. Validator kiểm tra ma trận DATA dạng list hàng, độ rộng
  và từng float hữu hạn. Không sửa ma trận để ép khớp model.
- Raw input từ chối `TransformResult` và `LabeledTransformResult`.
  Sau khi tách ma trận khỏi kết quả, caller chịu trách nhiệm giữ
  thông tin về giai đoạn input. Giá trị số không đủ để nhận biết đã
  transform hai lần.
- Missing, NaN, vô cực, kiểu sai và category lạ tuân theo cấu hình
  đã fit. Lỗi có bước xử lý, feature và số hàng hoặc batch khi có.
  Thống kê gồm hàng vào/ra và số missing, NaN, invalid, imputed, unknown
  category tổng thể và theo feature. Dùng `feature_schema_version`,
  `feature_mapping_version` và `preprocessing_version` để đối chiếu.
  Thống kê không chứa giá trị raw. Metadata state phục vụ tích hợp
  có thể chứa từ vựng category đã fit.
- Batch 1, 16, 256 và 1.024 đã được so sánh với transform toàn bộ.
  Pipeline giữ tối đa một lô đầu vào tại một thời điểm. Kết quả trước
  lỗi batch sau vẫn có thể đã được tiêu thụ. Iterable rỗng yield
  không có batch, và transform trực tiếp trả ma trận rỗng.

## Kiểm thử và giới hạn

Test DATA-10 dùng fixture synthetic, bao gồm checksum, fit scope,
one-hot, schema, dtype, NaN/vô cực, label/provenance và batch có lỗi.
Chạy:

```powershell
python -m pytest tests/data/test_data10_inference.py -v
python -m pytest tests/data -q
python -m compileall -q src/data tests/data
python -m pip check
git diff --check
```

Đặt `WIFI_ZENODO_ROOT` để chạy các smoke test PKL hiện có. Zenodo v1
vẫn dùng state thử nghiệm. Ngữ nghĩa feature và AWID3 CSV chính thức
chưa được xác minh đầy đủ, split chính thức còn BLOCKED. DATA-10
không cung cấp OOD detector hoặc xác lập G1/G2/G3/G4.

Kiểm thử cục bộ tại commit `9376e0b` trên CPython 3.11.18 với
`WIFI_ZENODO_ROOT` cho kết quả 216 test DATA đạt, 0 lỗi và 0 bỏ qua,
gồm smoke test PKL thật. Regression test xác nhận kết quả batch khớp
transform trực tiếp khi generator dùng lại cùng một dict.

Ở commit `4c57c54`, Python 3.14.2 đạt 215 test DATA trước khi bổ sung
regression test này. Kết quả cục bộ chưa xác nhận CI của PR.
