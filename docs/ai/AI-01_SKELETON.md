# AI-01 Chuẩn bị skeleton train và evaluate

Branch chuẩn bị Wave 0.2, xuất phát từ AI-00 tại `6b9a39d`. PR #6 đã merge vào develop. G0 và các quyết định S0 liên quan vẫn chờ nhóm xác nhận.

- `src/models/base.py` định nghĩa classifier fit/predict và giao diện detector fit trên mẫu Normal rồi trả score. Adapter sau này phải khai báo chiều score và ngưỡng riêng.
- `src/training/validation.py` kiểm tra tên/thứ tự cột, chiều, số hữu hạn và nhãn theo schema truyền vào. Tên lớp theo thứ tự canonical do bên gọi cung cấp. Ma trận nhận các hàng dưới dạng sequence và giá trị Python int/float sau transform của DATA.
- `src/training/train.py` chứa cấu hình và seed. Luồng chạy kiểm tra cả Train và Validation, tạo mock từ factory, fit trên Train với seed truyền trực tiếp rồi dự đoán trên Validation. Không có tham số Test hoặc bước fit preprocessing. Adapter chịu trách nhiệm áp dụng seed cho thư viện của nó.
- `src/evaluation/evaluate.py` kiểm tra nhãn, số dòng và score theo thứ tự lớp do bên gọi khai báo. Báo cáo chứa metadata, class order, số mẫu và trạng thái metric. Metric chưa triển khai là JSON null.
- `tests/models/test_ai01.py` dùng dữ liệu nhỏ và classifier giả nằm riêng trong test. Báo cáo luồng chạy mang nhãn synthetic/mock và chỉ dùng để kiểm thử chuẩn bị.

Tên feature, thứ tự lớp, nhãn, ma trận và từng hàng feature hoặc score phải là sequence có thứ tự, ví dụ list hoặc tuple. Validator trả `ValueError` theo trường khi gặp None, scalar, chuỗi, dữ liệu nhị phân, set, mapping hoặc hàng sai cấu trúc. Ô feature và score nhận int hoặc float hữu hạn, loại bool. Score giữ thứ tự cột theo class order và chưa mang ý nghĩa xác suất hiệu chuẩn.

Train phải có mẫu cho mọi lớp trong cấu hình. Validation có thể thiếu lớp và trường `validation_missing_classes` liệt kê chúng theo class order. Cả hai tập được kiểm tra trước khi gọi model factory. Evaluation chụp bản sao metadata dưới dạng JSON hợp lệ, yêu cầu khóa chuỗi và từ chối object không tuần tự hóa được hoặc giá trị không hữu hạn.

Chạy từ thư mục gốc bằng `python -B -m unittest discover -s tests/models -v`. Bộ test gồm 6 test skeleton và 8 test hardening bao phủ các lỗi review, dữ liệu sai kiểu, độ phủ lớp, đầu ra mock, lỗi model và schema thay đổi. Cả 14 test đã chạy đạt trên Python 3.13.9 và Python 3.11.9 portable, chỉ dùng thư viện chuẩn.

Chính sách dependency và lệnh chạy chung chờ G0. Vị trí feature names trong metadata và ranh giới transform chờ S0. Schema AWID3, model production, artifact và metrics thực nghiệm thuộc các wave sau.

Sau nghiệm thu AI-00 và xác nhận G0, đồng bộ branch AI chính với develop và đưa phần chuẩn bị đã review vào quy trình AI-01 chính thức. AI-02 xây fixture dùng chung sau nghiệm thu AI-01. AI-03 bổ sung adapter Random Forest sau AI-02 và S0. AI-04 hoàn thiện phần tính metric.
