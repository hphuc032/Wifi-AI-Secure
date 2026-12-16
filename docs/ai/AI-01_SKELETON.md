# AI-01 Chuẩn bị skeleton train và evaluate

AI-01 thuộc Wave 0.2. PR #6 đã merge vào develop. G0 và các quyết định S0 liên quan vẫn chờ nhóm xác nhận. Phạm vi AI-01 dùng lại các protocol trong `src/models/base.py` và validator trong `src/training/validation.py` đã tích hợp trên develop.

- `src/models/base.py` định nghĩa classifier fit/predict và giao diện detector fit trên mẫu Normal rồi trả score. Adapter sau này phải khai báo chiều score và ngưỡng riêng.
- `src/training/validation.py` kiểm tra tên/thứ tự cột, chiều, số hữu hạn và nhãn theo schema truyền vào. Tên lớp theo thứ tự canonical do bên gọi cung cấp. Ma trận nhận các hàng dưới dạng sequence và giá trị Python int/float sau transform của DATA.
- `src/training/train.py` chứa cấu hình và seed. Luồng chạy kiểm tra cả Train và Validation, tạo mock từ factory, fit trên Train với seed truyền trực tiếp rồi dự đoán trên Validation. Không có tham số Test hoặc bước fit preprocessing. Adapter chịu trách nhiệm áp dụng seed cho thư viện của nó.
- `src/evaluation/evaluate.py` kiểm tra nhãn, số dòng và score theo thứ tự lớp do bên gọi khai báo. Báo cáo chứa metadata, class order, số mẫu và trạng thái metric. Metric chưa triển khai là JSON null.
- `tests/models/test_ai01.py` dùng dữ liệu nhỏ và classifier giả nằm riêng trong test. Báo cáo luồng chạy mang nhãn synthetic/mock và chỉ dùng để kiểm thử chuẩn bị.

Tên feature, thứ tự lớp, nhãn, ma trận và từng hàng feature hoặc score phải là sequence có thứ tự, ví dụ list hoặc tuple. Validator trả `ValueError` theo trường khi gặp None, scalar, chuỗi, dữ liệu nhị phân, set, mapping hoặc hàng sai cấu trúc. Ô feature và score nhận int hoặc float hữu hạn, loại bool. Score giữ thứ tự cột theo class order và chưa mang ý nghĩa xác suất hiệu chuẩn.

Train phải có mẫu cho mọi lớp trong cấu hình. Validation có thể thiếu lớp và trường `validation_missing_classes` liệt kê chúng theo class order. Cả hai tập được kiểm tra trước khi gọi model factory. Evaluation chụp bản sao metadata dưới dạng JSON hợp lệ, yêu cầu khóa chuỗi và từ chối object không tuần tự hóa được hoặc giá trị không hữu hạn.

Chạy riêng AI-01 từ thư mục gốc bằng `python -B -m unittest discover -s tests/models -p "test_ai01*.py" -v`. Hai file test dùng thư viện chuẩn, gồm 6 test skeleton và 8 test hardening. Các test kiểm tra cả trường hợp đầu vào lỗi trước khi tạo model, thứ tự lớp, metadata và lỗi model.

`metadata.feature_names` ghi lại thứ tự cột của lần chạy mock. Việc chốt schema và ranh giới transform chung thuộc S0. Các score đầu vào được kiểm tra theo chiều và tính hữu hạn. Bên gọi chịu trách nhiệm truyền đúng thứ tự lớp.

PR này không bổ sung adapter, fixture dùng chung, tính metric thực nghiệm, preprocessing hoặc inference. Chỉ dùng dữ liệu synthetic với mock trong test.
