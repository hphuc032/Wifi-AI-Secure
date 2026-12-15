# Nền tảng preprocessing chỉ fit trên Train

```python
from src.data.preprocessing import DataPreprocessor, PreprocessingConfig

config = PreprocessingConfig(numeric_missing="median", standardize=True,
                             categorical_encoding="one_hot", unknown_category="ignore")
processor = DataPreprocessor(schema, config).fit(X_train)
valid = processor.transform(X_valid)
test = processor.transform(X_test)
processor.save("fixture-preprocessor.json")
loaded = DataPreprocessor.load("fixture-preprocessor.json", expected_schema=schema)
```

Đầu vào là iterable các mapping feature đã làm sạch, theo đúng thứ tự schema. Không truyền label. `transform` trả ma trận float, tên feature đầu ra và metadata. Đầu vào Train rỗng, thiếu feature, sai thứ tự hoặc giá trị numeric không hữu hạn đều trả lỗi. Transform rỗng trả ma trận rỗng cùng metadata.

Mean, median hoặc constant điền giá trị thiếu từ trạng thái Train. Standardization dùng mean và độ lệch chuẩn tổng thể sau imputation, scale bằng 1 nếu cột hằng. Với mean/median, cột Train toàn thiếu cần chính sách constant. Mean và phương sai tích lũy trực tuyến. Median chính xác giữ giá trị số Train trong RAM. Tập categorical giữ các giá trị Train phân biệt. Dùng transform từng batch để giới hạn kích thước ma trận đầu ra.

Missing category có mã riêng. Ordinal dùng các mã theo thứ tự từ điển. One-hot chỉ bật khi cấu hình tường minh, cần review cardinality trước khi dùng. Category chưa thấy có thể gây lỗi hoặc được mã hóa -1 cho ordinal và vector toàn 0 cho one-hot. Các lựa chọn giữ nguyên sau fit. JSON có phiên bản định dạng, schema, cấu hình, thống kê và category theo thứ tự mã. Không có pickle.

Kiểm thử xác nhận Train [1, 3] cho center 2, scale 1 và Validation [1000] không đổi thống kê. Xem [hợp đồng DATA-07](PREPROCESSING_PIPELINE_REPORT.md) để biết kết quả thử nghiệm trên Zenodo v1. State dùng chính thức vẫn cần split DATA-06 và kiểm tra leakage.
