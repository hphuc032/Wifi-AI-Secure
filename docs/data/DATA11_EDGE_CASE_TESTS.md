# DATA-11 Kiểm thử trường hợp biên

Phạm vi gồm loader CSV, FeatureSchema, cleaning và preprocessing.
Các fixture CSV và JSON do pytest tạo trong thư mục tạm. Smoke test
Zenodo PKL dùng bộ đọc an toàn khi đặt `WIFI_ZENODO_ROOT`.

| Nhóm | Hành vi đã kiểm tra |
| --- | --- |
| CSV | File/path hoặc encoding lỗi, file rỗng, header thiếu/rỗng/trùng, cột thiếu/thừa/sai thứ tự, hàng ngắn/dài, quote lỗi, text trong cột số và vô cực. Lỗi có file tương đối và dòng khi xác định được. |
| Khôi phục CSV | Sau một batch hợp lệ, lỗi ở batch sau kết thúc iterator bằng ngoại lệ. Batch đầu chỉ là kết quả từng phần. Tệp đóng khi lỗi, duyệt hết hoặc gọi `close()`. Lần đọc file hợp lệ tiếp theo chạy độc lập. |
| Schema | Tên trống/trùng, feature trùng nhãn, khai báo dtype sai, input columns thiếu, mã nhãn trùng/âm, nhãn lạ, JSON trùng khóa hoặc sai cấu trúc, và phiên bản không khớp khi caller truyền `expected_version`. Giữ nguyên thứ tự feature khai báo. |
| Cleaning | Missing chuẩn và tùy chỉnh, số rất lớn, NaN, vô cực, chuỗi boolean, category bất kỳ, batch rỗng và các chính sách duplicate. Giá trị raw sai kiểu báo lỗi có nguồn, dòng và tên cột. Cột nhãn thiếu bị từ chối; ô nhãn trống được giữ riêng để bước có nhãn từ chối. |
| Preprocessing | Train rỗng/toàn thiếu, cột hằng/gần hằng, median của số lớn, kiểu sai, nhãn trống/lạ, shape hoặc thứ tự sai, kích thước batch không hợp lệ và state hỏng. Fit bị từ chối trước khi đọc iterator. Một lần transform lỗi không đổi state và lần gọi kế tiếp vẫn chạy được. |
| Tái lập | Đối chiếu từng dòng với nhiều dòng, batch 1 và các batch lớn, generator một lượt, save/load, biến đổi lặp và giữ nguyên raw record cùng provenance. |

## Phạm vi OOD

Kiểm thử đưa giá trị hữu hạn rất lớn và rất nhỏ so với Train, cùng
category chưa xuất hiện và tổ hợp mới. Min–max dùng tham số Train và
có thể cho kết quả ngoài [0, 1]. Nếu phép tính vượt miền float hữu hạn,
transform trả lỗi. Category lạ theo chế độ error/ignore, và chế độ
ignore có bộ đếm. Schema, chiều đầu ra và state Train giữ nguyên.

Pipeline hiện tại chưa có bộ phát hiện OOD thống kê. Bộ đếm invalid,
missing và category lạ chỉ mô tả chất lượng dữ liệu có thể đo được.
Bài thử này không xác nhận split độc lập hay G2.

## Tái lập

```powershell
python -m pytest tests/data/test_loader.py -v
python -m pytest tests/data/test_cleaning.py -v
python -m pytest tests/data/test_feature_schema.py -v
python -m pytest tests/data/test_preprocessing.py -v
python -m pytest tests/data/test_preprocessing_contract.py -v
python -m pytest tests/data -q
python -m compileall -q src/data tests/data
python -m pip check
git diff --check
```

Đặt `WIFI_ZENODO_ROOT` trỏ tới thư mục Zenodo v1 đã giải nén để chạy cả
smoke test PKL. Kiểm thử CSV biên không cần gói AWID3 CSV gốc.
