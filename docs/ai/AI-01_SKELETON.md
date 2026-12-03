# AI-01 Chuẩn bị skeleton train và evaluate

Branch chuẩn bị Wave 0.2, xuất phát từ AI-00 tại `6b9a39d`. PR #6 và G0 đang chờ nghiệm thu nhóm.

- `src/models/base.py` định nghĩa classifier fit/predict và giao diện detector fit trên mẫu Normal rồi trả score. Adapter sau này phải khai báo chiều score và ngưỡng riêng.
- `src/training/validation.py` kiểm tra tên/thứ tự cột, chiều, số hữu hạn và nhãn theo schema truyền vào. Tên lớp theo thứ tự canonical do bên gọi cung cấp. Ma trận nhận các hàng dưới dạng sequence và giá trị Python int/float sau transform của DATA.
- `src/training/train.py` chứa cấu hình và seed. Luồng chạy kiểm tra cả Train và Validation, tạo mock từ factory, fit trên Train với seed truyền trực tiếp rồi dự đoán trên Validation. Không có tham số Test hoặc bước fit preprocessing. Adapter chịu trách nhiệm áp dụng seed cho thư viện của nó.
- `src/evaluation/evaluate.py` kiểm tra nhãn, số dòng và score theo thứ tự lớp do bên gọi khai báo. Báo cáo chứa metadata, class order, số mẫu và trạng thái metric. Metric chưa triển khai là JSON null.
- `tests/models/test_ai01.py` dùng dữ liệu nhỏ và classifier giả nằm riêng trong test. Báo cáo luồng chạy mang nhãn synthetic/mock và chỉ dùng để kiểm thử chuẩn bị.

Chạy từ thư mục gốc bằng `python -B -m unittest discover -s tests/models -v`. Chỉ dùng Python standard library. Mục tiêu Python 3.11 theo Project Plan. Chính sách dependency và lệnh chạy chung chờ G0. Vị trí feature names trong metadata và ranh giới transform chờ S0. Không có schema AWID3, model production, artifact hoặc metrics thực nghiệm trong phần chuẩn bị.

Sau nghiệm thu AI-00 và xác nhận G0, đồng bộ branch AI chính với develop và đưa phần chuẩn bị đã review vào quy trình AI-01 chính thức. AI-02 xây fixture dùng chung sau nghiệm thu AI-01. AI-03 bổ sung adapter Random Forest sau AI-02 và S0. AI-04 hoàn thiện phần tính metric.
