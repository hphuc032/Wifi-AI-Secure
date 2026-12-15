# Kiểm soát rò rỉ dữ liệu AWID3

- Giữ gói gốc ở vùng chỉ đọc; ghi nguồn, phiên bản, SHA-256 và đường dẫn tương đối trong inventory. Giữ thông tin capture/session làm metadata để chia tập và truy nguyên.
- Xem xét bản ghi trùng trong và giữa capture trước khi chia. Profiler so khớp giá trị gốc theo tên cột, chỉ giữa các tệp cùng tập tên cột. Cần kiểm tra riêng các bản ghi gần trùng, các schema khác nhau và tương quan theo thời gian.
- Ưu tiên nhóm theo capture/session khi có bằng chứng; kiểm tra độ phủ lớp trên từng tập. Nếu không đủ thông tin nhóm, ghi giới hạn và thống nhất phương án với nhóm trước khi chốt split.
- Rà soát đường dẫn, địa chỉ IP/MAC, định danh thiết bị và trường gán nhãn để tránh đặc trưng tiết lộ lớp hoặc môi trường lab. Giữ thứ tự đặc trưng từ schema đã review.
- Chốt nhãn chuẩn sau khi đối chiếu giá trị gốc và tài liệu phát hành. Lưu ánh xạ, thứ tự feature, phiên bản transformer và manifest split với artifact.
- Sau khi chia, chỉ fit imputer, scaler, encoder và bộ chọn feature trên Train. Chỉ cân bằng lớp trên Train. Dùng transformer đã fit cho Validation/Test. Dùng Validation để tuning và giữ Test cho đánh giá cuối.
- DATA-01/02 chỉ kiểm kê và đo chất lượng. [Hợp đồng tích hợp](../INTERFACE_CONTRACT.md)

## Kết luận DATA-08 cho Zenodo v1

Đã xác minh trùng lặp và overlap theo nội dung bản phát hành. Các view
50/100/200 có chung nhiều đoạn, và cùng một vector feature có thể xuất
hiện với nhiều nhãn block. Giữ nhóm phụ thuộc nguyên vẹn và kiểm tra
lại toàn bộ partition trước khi chứng nhận. Chứng nhận split vẫn
BLOCKED do thiếu lineage capture/session đã xác minh.
[Báo cáo DATA-08](DATA08_COMPLETION_REPORT.md)
