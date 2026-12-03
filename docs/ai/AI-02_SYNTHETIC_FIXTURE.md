# AI-02 Prototype dữ liệu tổng hợp

Fixture Wave 0.3 nằm trong `tests/models/fixtures/synthetic.py` trên branch chuẩn bị riêng. Prototype dùng thư viện chuẩn Python và kế thừa skeleton AI-01 tại `deea805`. Dữ liệu chỉ phục vụ kiểm thử schema, phân tách dữ liệu và luồng mock. Phân bố nhân tạo không đại diện cho AWID3 hoặc lưu lượng Wi-Fi.

## Tạo dữ liệu và kiểm tra các tập

`build_dataset()` mặc định dùng seed 42, ba feature và ba lớp. Truyền `n_features` để đổi số cột. Khi đổi `n_classes`, truyền cả ba vector `train_counts`, `valid_counts` và `test_counts` với một số nguyên không âm cho mỗi lớp theo thứ tự canonical. Tổng mỗi vector là kích thước split. Train phải có mẫu cho mọi lớp. Validation và Test có thể thiếu lớp, nhưng cả ba tập đều phải có dữ liệu.

Feature có thứ tự `synthetic_feature_0` đến `synthetic_feature_2` trong cấu hình mặc định. Label mapping gồm `synthetic_class_0 → 0`, `synthetic_class_1 → 1`, `synthetic_class_2 → 2`. Mỗi split sinh độc lập từ `3 * seed + split_index`, xáo thứ tự nhãn rồi sinh số thực trong khoảng riêng của từng lớp. Chính sách này chỉ áp dụng cho fixture. Không có bước học preprocessing.

| Tập | Seed dẫn xuất | Số hàng | Số mẫu theo thứ tự lớp | ID đầu tiên |
| --- | ---: | ---: | --- | --- |
| Train | 126 | 10 | 6, 3, 1 | `synthetic-42-train-0` |
| Validation | 127 | 3 | 2, 1, 0 | `synthetic-42-valid-0` |
| Test | 128 | 3 | 1, 1, 1 | `synthetic-42-test-0` |

Manifest lưu seed dẫn xuất, số hàng, chiến lược sinh và ID theo chỉ số hàng. ID không đi vào X. Fixture tự kiểm tra ID trùng hoặc sai số lượng và từ chối vector feature trùng chính xác giữa các tập, kể cả khi ID khác. Kiểm tra này không đánh giá near-duplicate hoặc rò rỉ theo capture trên dữ liệu thật.

Metadata chứa nguồn `synthetic`, phiên bản fixture, seed, số cột và lớp, mapping, phân bố mỗi split và SHA-256 của JSON canonical chứa schema. Fingerprint phụ thuộc schema và thứ tự, độc lập với seed và số hàng. `metadata.feature_names` là đề xuất prototype cho S0.

## Dùng với AI-01

Fixture trả tuple theo thứ tự `(X_train, X_valid, X_test, y_train, y_valid, y_test, metadata)`. Adapter `training_inputs(dataset)` lấy cấu hình, Train và Validation. Test chỉ có mặt trong tuple phục vụ kiểm thử contract, không được đọc để fit, dự đoán hay chọn mô hình.

```python
from fixtures.synthetic import build_dataset, training_inputs

config, train, validation = training_inputs(build_dataset(seed=42))
# Trong test, truyền config, train, validation và mock_factory vào train_and_validate.
```

Import trên dành cho các test dưới `tests/models` khi chạy discovery. Từ thư mục gốc chạy `python -B -m unittest discover -s tests/models -v`. Suite giữ 14 test AI-01 và bổ sung 6 test AI-02, gồm thử chèn ID và vector trùng, truyền sentinel ở vị trí Test, và kiểm tra mock chỉ fit Train và predict Validation. Ví dụ prediction/event dùng ID và timestamp thử nghiệm, nhãn canonical synthetic, source synthetic và bỏ confidence. Ví dụ không thực thi alert policy hoặc Predictor của APP.

## Điều kiện tích hợp

Để chuyển prototype thành fixture chính thức, cần nghiệm thu AI-01, thống nhất cách bàn giao fixture, và review PR AI-02 theo workflow nhóm. Tại S0, DATA/AI/APP xác nhận vị trí feature names, shape và thứ tự, mapping canonical, nguồn sự kiện synthetic và cách APP xử lý trường confidence bị lược bỏ. Chính sách môi trường và dependency chung vẫn thuộc G0. AI-03 bắt đầu sau khi AI-02 được nghiệm thu và S0 được xác nhận.
