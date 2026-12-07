# AI-03 Random Forest trên dữ liệu synthetic

Branch chuẩn bị dựa trên AI-02. `train_random_forest(config, train, validation, git_sha, forest_config)` dùng tham số keyword và trả model đã fit cùng báo cáo Validation. Bước kiểm tra chung từ AI-01 xác minh schema, thứ tự feature, hàng số hữu hạn và độ phủ lớp Train trước khi fit. Adapter nhận ma trận theo thứ tự đó, giữ thứ tự hàng, sắp cột score theo class order, và dùng thứ tự canonical để xử lý đồng điểm. predict trước fit báo lỗi. Seed lấy từ TrainingConfig. API không nhận Test. Báo cáo ghi trained/synthetic, cấu hình, SHA do bên chạy truyền và dependency versions. Metrics AI-03 vẫn là placeholder; AI-04 bổ sung riêng.

Config mặc định 64 trees, max_depth 12, min_samples_leaf 1, class_weight None và n_jobs 1. Có thể chọn balanced hoặc balanced_subsample. Giới hạn 256 trees, 4 workers, max_depth hữu hạn tối đa 32 hoặc None nếu được chọn rõ. Chỉ vận hành trên fixture nhỏ trong task này.

Trong môi trường Python 3.11.9 riêng, cài `python -m pip install scikit-learn==1.7.2 numpy==2.4.6 scipy==1.16.3 joblib==1.5.3 threadpoolctl==3.6.0`, rồi chạy từ root `python -B -m unittest discover -s tests/models -v`. Python 3.11.9 đạt 22/22 test. Fixture test dùng 5 feature, Train 60/24/12 và Validation 12/8/0. Score tái lập cùng seed và được kiểm tra với thứ tự canonical đảo so với sklearn. Không xuất confidence hiệu chuẩn hoặc lưu model binary.

Trước khi dùng AWID3, DATA bàn giao schema, mapping, split manifest và preprocessor đã xác minh. Cần quyết định dependency chung và nghiệm thu các gate theo master plan.

Ở branch hardening, `git_sha` phải là SHA đầy đủ 40 ký tự hex chữ thường. Runner truyền SHA đã xác minh cho lần chạy. Adapter ghi seed sau khi fit thành công để evaluator đối chiếu với run metadata.
