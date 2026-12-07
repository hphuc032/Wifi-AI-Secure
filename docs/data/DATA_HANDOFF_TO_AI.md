# Bàn giao dữ liệu cho Quốc Đạt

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
