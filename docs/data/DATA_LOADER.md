# DATA-03 Đọc CSV theo lô

`iter_csv_batches(path, schema=None, chunk_size=4096, encoding=None)` nhận một CSV hoặc thư mục có nhiều CSV trong các thư mục con. Lô thuộc một tệp, theo thứ tự đường dẫn. Hard link trỏ cùng tệp vật lý chỉ đọc một lần. Tệp khác có cùng nội dung vẫn giữ provenance riêng để đánh giá trùng theo inventory.

```python
from src.data.loader import iter_csv_batches

for batch in iter_csv_batches("local/synthetic", chunk_size=1024,
                              dataset_source="synthetic-fixture"):
    for record in batch:
        print(record.provenance.source_file, record.provenance.row_number)
```

Provenance có đường dẫn tương đối, dòng vật lý bắt đầu bản ghi, nguồn, phiên bản và capture ID tùy chọn. Chỉ cấp `capture_ids` khi có ánh xạ nguồn đáng tin cậy. Loader dùng nhận diện BOM của inventory, mặc định UTF-8. Khi có schema, loader kiểm tra header đầy đủ và giá trị numeric không thiếu. Categorical giữ kiểu chuỗi CSV. Dòng lỗi, encoding, số trường sai và schema lệch đưa ra lỗi có tệp và vị trí. Lô đã yield có thể đã được tiêu thụ trước lỗi ở phần sau, nên tác vụ cần đánh dấu lần chạy thất bại nếu iterator kết thúc bằng lỗi.

RAM cho bản ghi giới hạn theo chunk. Loader mở một tệp mỗi lần, đóng khi duyệt hết hoặc đóng iterator. Dùng `contextlib.closing` nếu cần dừng sớm nhưng còn giữ generator. Với luồng audit/clean giá trị numeric lỗi, đọc không truyền schema rồi truyền schema vào cleaner để đếm lỗi. Đã kiểm thử trên CSV tổng hợp, đang chờ AWID3 thật.
