# DATA-08 Class Imbalance và Leakage Audit

| Phạm vi | Trạng thái |
| --- | --- |
| Công cụ và fixture | IMPLEMENTED |
| Mất cân bằng theo file và cấu hình Zenodo v1 | VERIFIED |
| Trùng lặp, xung đột nhãn, chồng lấn nội dung release | VERIFIED trong phạm vi các phép đo được nêu |
| Tổng thể audit | PARTIAL do chưa chứng nhận được split chính thức |
| Capture/session/sequence gốc và chứng nhận xuyên partition | BLOCKED |
| Chạy thử gán block có nguy cơ rò rỉ | EXPERIMENTAL, bị bác bỏ |
| G2 Dataset Ready | BLOCKED |

## Bằng chứng trên gói phát hành

Bộ đọc opcode quét cả 39 PKL, 149.481 lượt block trong ba view, từng
file một. Kiểm tra 40 thành viên theo SHA-256 inventory. Kết quả file,
lớp, nhóm và overlap khớp bằng chứng DATA-01/02 và provenance đã nhập.
Dấu vân tay dòng được lưu tạm trên đĩa trong phép so khớp toàn bộ cửa sổ.
Các ví dụ có file và chỉ số block/dòng từ 0 được lấy tối đa hai block
đầu mỗi file, tối đa bốn ví dụ mỗi loại. Ví dụ không phải mẫu số quần thể.
Phép kiểm bổ sung đọc PKL nhỏ nhất theo số block ở mỗi view và tìm
cặp block kề đổi nhãn. Cả ba view có ví dụ đổi mã 0 → 4 và giữ nguyên
25, 50 hoặc 100 hàng feature tương ứng.

- **Trùng file và block.** Không có file trùng SHA-256. Trong mỗi
  cấu hình, không có block dư theo hash đầy đủ hay hash chuỗi feature
  bỏ nhãn. Điều này không loại trừ overlap ở cấp hàng hoặc giữa cấu hình.
- **Trùng hàng.** 12.237.160 lượt dư trong từng file. Có 22.218 lượt
  có ít nhất một bản khớp ở file khác cùng cấu hình và 12.806.930 lượt
  có bản khớp ở cấu hình khác. Các phép đếm có thể bao phủ cùng lượt
  xuất hiện, vì vậy không cộng chúng.
- **Xung đột nhãn ở cấp feature row.** 7.326.790 lượt thuộc 29.508 bộ
  feature xuất hiện với nhiều nhãn block. Bài báo gán nhãn cho cả cửa sổ.
  Kết quả không xác định nhãn frame gốc hay cho phép tự sửa nhãn.

| Cặp | Block nhỏ làm mẫu số | Feature nhỏ nằm nguyên vẹn trong block lớn | Cùng feature, có nhãn khác |
| --- | ---: | ---: | ---: |
| 50 → 100 | 85.427 | 68.963 (80,73%) | 1.304 |
| 50 → 200 | 85.427 | 68.963 (80,73%) | 2.175 |
| 100 → 200 | 42.707 | 42.707 (100%) | 522 |

149.442 cặp block kề trong file khớp ở stride nửa block. Mỗi block
nhỏ được đếm tối đa một lần trong từng phép đo, và có thể đồng thời
có khớp cùng nhãn và khác nhãn ở hai vị trí. Partial/near chỉ xét
prefix hoặc suffix theo ngưỡng đã mô tả trong JSON. Khớp chuỗi cho
thấy phụ thuộc nội dung. ID capture/session/sequence gốc vẫn
`UNRESOLVED`. [Phân tích provenance](CAPTURE_PROVENANCE_REPORT.md)

## Kiểm định split

DATA-08 nạp manifest DATA-06 và kiểm tra checksum, mapping và khối dữ
liệu đã gán. Kiểm tra chính thức cần đủ manifest, cả ba partition,
và một loại ID capture hoặc session đã xác minh phủ toàn bộ block.
Audit kiểm tra nhóm, trùng hàng/block, overlap, liên kết chồng lấn đã
biết và xung đột nhãn. Kiểm tra xung đột nhãn nghiêm ngặt xét cả
trường hợp trong cùng partition. Ngưỡng overlap lớn hơn block hoặc
block có nhãn không nhất quán bị từ chối để tránh kết quả PASS thiếu
phép kiểm. Trường tùy chọn như sequence ID vắng hoàn toàn được ghi
NOT_APPLICABLE khi lineage chính đã đủ. Với manifest Zenodo hiện tại,
mọi phép kiểm phụ thuộc partition là BLOCKED.

## Tái lập

Chạy ở thư mục dự án với NumPy. Giữ input và output ngoài thư mục
PKL gốc. CLI dùng thư mục output mới để giữ các bằng chứng nguồn.

```powershell
$evidence = 'data/processed/awid3_feature_fusion'
python -m src.data.data08_audit $dataset $evidence "$evidence/recheck"
```

Tạo `class_imbalance_report.json`, `duplicate_analysis_report.json`,
`overlap_analysis_report.json`, `leakage_audit.json` và `data08_summary.json`.
`leakage_audit.json` giữ probe cũ trong `representative_rejected_probe`.
Checksum nội dung loại trừ thời gian tạo. Để tính lại số đo dòng DATA-02
từ PKL, dùng lệnh profile trong README DATA với mapping nhãn
`--label-axis 16` rồi đối chiếu `files`, `groups` và `summary`.
Đặt `WIFI_ZENODO_ROOT` khi chạy `python -m pytest tests/data -v`
để bật kiểm thử tích hợp real PKL.

Regression trên Python 3.14.2 đạt 128/128, gồm bài thử chặn leakage
trên PKL thật. `compileall src/data tests/data` và `git diff --check`
đạt. Python 3.11 chưa được xác minh vì runtime chưa có trên máy.

## G2 · 2026-12-14

[Đối chiếu G2-02 đến G2-07](DATA_G2_AUDIT_REPORT.md) xác nhận một thành phần overlap Deauth, 0 nhóm nguồn độc lập đã xác minh. G2 BLOCKED. AI chỉ dùng Zenodo v1 ở chế độ EXPERIMENTAL. Chưa có manifest phát hành, thứ tự feature/class chính thức hoặc state TRAIN_ONLY để huấn luyện.
