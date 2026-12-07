# DATA-04 Làm sạch theo lô

```python
from src.data.cleaning import CleaningConfig, clean_batch

cleaned, report = clean_batch(batch, CleaningConfig(schema, strip_categories=True))
```

Đầu vào là lô `CsvRecord`. Đầu ra có feature theo thứ tự schema, nhãn nguyên văn tách riêng, provenance và báo cáo. Schema quyết định cột loại và lý do. Giá trị rỗng, khoảng trắng, token thiếu chuẩn và token bổ sung trở thành `None`. Numeric hữu hạn được chuyển sang float. Numeric lỗi và vô cực được đếm riêng rồi biểu diễn bằng `None` với chính sách `report`. Dùng `invalid_numeric="error"` nếu phải dừng trước khi chuyển sang preprocessing. Giá trị gốc vẫn nằm trong record nguồn. Cắt khoảng trắng của categorical là tùy chọn và không áp dụng cho label.

Báo cáo mô tả số hàng vào/ra, missing và invalid theo cột, cột ảnh hưởng, cột đã loại theo schema và cờ chất lượng. Ngưỡng gần hằng là 99% giá trị hiện diện cùng một giá trị. Cardinality cao là từ 50 giá trị phân biệt và tỷ lệ phân biệt ít nhất 95%. Missing cao từ 50%. Các cờ chỉ dùng để review. Không fit hoặc impute ở bước này.

Duplicate được đếm trên trường gốc, gồm cả label và cột bị loại. Mặc định `keep`, có thể chọn `drop` hoặc `error`. Cờ, bộ đếm và chính sách duplicate có phạm vi một batch. Dùng profiler hiện có để đo trùng qua batch/tệp trước khi chia tập. RAM tỷ lệ kích thước batch. Schema hoặc giá trị bị từ chối có tệp và dòng. Đã kiểm thử bằng fixture tổng hợp.
