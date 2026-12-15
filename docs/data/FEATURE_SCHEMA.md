# DATA-05 Schema và ánh xạ nhãn

```python
from src.data.feature_schema import FeatureSchema

schema = FeatureSchema(
    schema_version="fixture-v1",
    dataset_source="synthetic-fixture",
    feature_names=("length", "protocol"),
    numeric_features=("length",),
    categorical_features=("protocol",),
    label_column="outcome",
    label_mapping={"Bình thường": 0, "Khác": 1},
)
schema.save("fixture-schema.json")
```

`feature_names` quyết định thứ tự vector. Khai báo `input_columns` nếu label hoặc cột loại xuất hiện xen giữa feature. Thứ tự tương đối của feature phải khớp. `validate_columns` từ chối cột thiếu, thừa, trùng, rỗng hoặc sai thứ tự. `split_record` trả feature và label riêng. Sau cleaning dùng `encode_label(record.label)` để ánh xạ tường minh. Schema từ chối nhãn chưa có trong ánh xạ đã khai báo. Nếu chưa có ánh xạ, label giữ nguyên.

`ExcludedColumn` ghi tên, lý do, nhóm và trạng thái provisional. Có thể round-trip qua `to_dict/from_dict` hoặc JSON `save/load`. Tăng `schema_version` khi đổi thứ tự cột, mapping hoặc kiểu. Preprocessor có thể đối chiếu toàn bộ schema khi load. Ví dụ trên chỉ là fixture, `verified=False`. Header, label mapping, số lớp và schema AWID3 thật đang chờ kiểm kê và Gate G1.
