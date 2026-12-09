# DATA-01 Kiểm kê AWID3

**AWID3 CSV chính thức: BLOCKED.** Gói CSV của University of the Aegean vẫn chờ xác minh tại workspace.

**Gói dẫn xuất Zenodo v1:** xem [kiểm kê thực nghiệm](REAL_DATA_PROFILING_REPORT.md)
và `data/processed/awid3_feature_fusion/inventory.json` để tra cứu SHA-256,
kích thước, schema và số mẫu của từng tệp thuộc ba nhóm block.

Từ thư mục gốc, chạy lệnh dưới đây với đường dẫn local đã cấp quyền. Nếu bỏ `--dataset-path`, công cụ dùng `data/raw/awid3`.

```text
python -m src.data.cli inventory --dataset-path <thu-muc-csv> --source AWID3-CSV --version <dinh-danh-goi> --output <manifest-moi.json>
```

| Nội dung | Công cụ xuất | AWID3 thực tế |
| --- | --- | --- |
| Tệp và dung lượng | Tên, thư mục tương đối, định dạng theo đuôi, bytes, số tệp và số CSV | Chưa đếm |
| Toàn vẹn | SHA-256 theo byte gốc và nhóm checksum trùng | Chưa tính |
| CSV | Encoding chọn theo BOM hoặc mặc định UTF-8, header theo thứ tự, số bản ghi hợp lệ, số dòng sai độ rộng và lỗi đọc | Chưa kiểm tra |
| Khác biệt schema | Nhóm header so khớp cả tên lẫn thứ tự. Phân nhóm sơ bộ theo tên trường. | Chưa xác minh |
| Nguồn và bản phát hành | Tham số metadata `--source` và `--version` do người vận hành cung cấp | Chờ gói chính thức |

CSV nhiều dòng trong dấu nháy được tính là một bản ghi. Với dấu nháy hỏng hoặc lỗi giải mã, công cụ báo lỗi và số đếm có thể chỉ là phần đã đọc. Có thể chỉ định `--encoding` sau khi xác minh encoding. Archive được ghi như tệp thường nếu có trong thư mục, không tự giải nén. Kho dữ liệu và báo cáo JSON chứa metadata nội bộ nên được giữ ngoài Git.

**Đích bàn giao local:** `data/processed/awid3/inventory.json`. Xem [README DATA](../../src/data/README.md) để chạy với gói đã duyệt. Chưa tạo manifest AWID3 vì chưa có dữ liệu thực tế.
