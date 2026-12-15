# Bàn giao DATA Wave 0.1 và Gate G0

| Trạng thái | Nội dung |
| --- | --- |
| DONE | Khảo sát nguồn AWID3, chọn gói CSV, rà soát repository và hoàn thiện CLI kiểm kê/profiling. |
| BLOCKED | Chưa tìm thấy gói AWID3 CSV để tạo inventory.json và quality_report.json thực tế. Ảnh xác nhận yêu cầu được gửi, chưa xác minh gói và trạng thái phê duyệt hiện tại. |
| NEEDS TEAM REVIEW | Gate G0 cần cả ba thành viên xác nhận Python/dependencies, cấu trúc repo, cách chạy, quyền sở hữu, hợp đồng data và event. |

Tệp mới gồm hướng dẫn rò rỉ, bàn giao AI, tài liệu này và test CLI. Các thay đổi triển khai tập trung vào CLI, báo cáo lỗi đọc và hướng dẫn tạo JSON tái lập. Danh sách chi tiết nằm trong [PR #4](https://github.com/hphuc032/Wifi-AI-Secure/pull/4).

**Hoàng Phúc:** Xác nhận email duyệt AWID3 CSV và điều khoản dùng dữ liệu. Đặt dữ liệu ở máy local, sau đó chạy các lệnh trong [README DATA](../../src/data/README.md).

**Quốc Đạt:** Review [bàn giao AI](DATA_HANDOFF_TO_AI.md), dùng fixture để phát triển trước và đợi schema xác minh trước khi đặt chiều đầu vào và danh sách lớp.

**Tiến Đạt:** Giữ app dùng mock theo event contract. Cùng nhóm thống nhất quy tắc Git cho dữ liệu/artifact và các lệnh khởi chạy.

Windows/Python 3.14.2: 23 test tổng hợp đã qua. Compileall, kiểm tra cú pháp theo Python 3.11 và git diff --check đã qua. Chưa chạy trên runtime Python 3.11 hoặc Linux.
