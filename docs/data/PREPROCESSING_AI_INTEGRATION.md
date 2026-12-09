# Tích hợp preprocessing với Predictor

## Nạp mapping, state và transform inference

```python
from pathlib import Path

from src.data.feature_mapping import FeatureMapping
from src.data.preprocessing import DataPreprocessor

artifacts = Path("data/processed/awid3_feature_fusion")
mapping = FeatureMapping.load(artifacts / "feature_mapping.json")
schema = mapping.to_schema()
processor = DataPreprocessor.load(state_path, expected_schema=schema)

# X_incoming là ordered mappings, DataFrame-like hoặc NumPy matrix 2D.
# Với NumPy, truyền tuple tên cột thật nhận từ nguồn.
transformed = processor.transform(X_incoming, feature_names=incoming_column_names)
assert transformed.feature_names == predictor_feature_names
predictions = predictor.predict(transformed.matrix)

# Nếu backend trả mã số cho một lớp:
raw_label = processor.decode_label(encoded_class)
display_name = mapping.class_names[raw_label]
```

`predictor_feature_names` lấy từ metadata model, theo đúng thứ tự đầu ra
của preprocessor đi cùng model. Với DataFrame-like, thứ tự được đọc từ
`.columns`; với ordered mappings, có thể bỏ `feature_names`. Input chỉ
gồm feature; API inference không yêu cầu nhãn. `transformed.statistics`
trả số đếm chất lượng và `transformed.label_mapping` trả map nhãn gốc
sang mã. Mapping Zenodo v1 dùng `feature_00` đến `feature_15` và mã
`0–13`. Các tên lớp nằm trong `mapping.class_names`.

Khi đủ điều kiện chạy chính thức, dùng state được fit từ Train của
manifest đã duyệt. File `preprocessing_state.experimental.json` dùng
để thử hợp đồng API. Predictor đang triển khai cần state đúng bộ model.

## PKL và CSV có nhãn

```python
from src.data.cleaning import CleaningConfig, clean_batch
from src.data.pickle_loader import iter_pickle_batches

for raw_batch in iter_pickle_batches(group_path, schema, mapping=mapping, dataset_root=dataset_root):
    cleaned, cleaning_quality = clean_batch(raw_batch, CleaningConfig(schema, invalid_numeric="error"))
    result = processor.transform_records(cleaned)
    X, y = result.features.matrix, result.labels
    original_y, source = result.original_labels, result.provenance
```

Với CSV thay iterator bằng `iter_csv_batches` và dùng schema của CSV đó.
Giữ báo cáo cleaning để truy nguyên lỗi raw đã phát hiện ở bước trước
transform. Provenance PKL giữ file và tọa độ trong release. Capture và
session gốc chưa xác minh.

## Tái lập kiểm thử

```powershell
# Môi trường kiểm thử có pytest và NumPy.
$env:WIFI_ZENODO_ROOT = '<thu-muc-zenodo-v1-da-giai-nen>'
$env:WIFI_PREPROCESSING_EXPERIMENTAL_STATE = 'data/processed/awid3_feature_fusion/preprocessing_state.experimental.json'
python -m pytest tests/data -v
python -m compileall src/data
git diff --check
```

Nếu không đặt `WIFI_ZENODO_ROOT`, pytest bỏ qua smoke test real PKL.
Output state chỉ được ghi khi cung cấp biến môi trường output. Để xem
log của từng kích thước block, chạy smoke test với `-s`.
