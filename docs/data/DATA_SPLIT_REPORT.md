# DATA-06 Báo cáo Zenodo v1

**Split Engine, group-based split, manifest và leakage validation đã
triển khai. Split chính thức, state chính thức và G2 Dataset Ready
đều BLOCKED.**

## Bằng chứng lineage

| Trường | Có trong gói | Bằng chứng | Trạng thái |
| --- | --- | --- | --- |
| Capture ID | Không | PKL chỉ có shape và scalar sau tiền xử lý | UNRESOLVED |
| Session ID | Không | Zenodo và INFO.pdf không có khóa nối session | UNRESOLVED |
| PCAP ID gốc | Không | AWID3 có PCAP gốc, gói PKL thiếu liên kết về file đó | UNRESOLVED |
| Timestamp và chỉ số dòng gốc | Không | Bài báo mô tả bỏ timestamp trước windowing. Thiếu bảng ánh xạ về dòng nguồn. | UNRESOLVED |
| Block index trong PKL | Có | Tọa độ trục đầu của ndarray, từ 0 | VERIFIED |
| File phát hành | Có | Đường dẫn tương đối và SHA-256 của 39 PKL | VERIFIED |
| Kịch bản nguồn | Có bằng chứng gián tiếp | Chỉ số file và số block khớp INFO.pdf, không định danh capture | INFERRED |

Xác minh lại SHA-256 của cả 40 thành viên gói giải nén với inventory.
Khảo sát thư mục dự án và gói tải không thấy CSV/PCAP gốc để nối từng
block. Nguồn công bố mô tả gói dẫn xuất và các cửa sổ trượt nửa block.
[Zenodo v1](https://zenodo.org/records/17406710) ·
[Phương pháp trong bài báo](https://link.springer.com/article/10.1007/s10207-026-01224-2) ·
[AWID3 gốc](https://icsdweb.aegean.gr/awid/awid3)

## Bằng chứng component

| Hàng/block | Block | Lượt dòng | Cạnh kề đã xác minh | Chặn trên số component khi xét cạnh kề |
| ---: | ---: | ---: | ---: | ---: |
| 50 | 85.427 | 4.271.350 | 85.414 | 13 |
| 100 | 42.707 | 4.270.700 | 42.694 | 13 |
| 200 | 21.347 | 4.269.400 | 21.334 | 13 |

Mỗi file tạo thành một chuỗi liên thông qua cạnh kề. Khi xét cả 39
file, toàn bộ block 100 có khớp toàn chuỗi trong block 200. Do đó mỗi
component ban đầu của một file 100 nối đến ít nhất một file 200, cho
chặn trên 26 component khi thêm các cạnh này. Khớp 50 → 100 và 50 → 200
đạt 80,73%. Có thể còn các cạnh khác làm giảm số component. Số component
và danh tính capture thật vẫn chưa xác định. Một view riêng cũng chưa
đủ để chứng minh tính độc lập theo capture. [Đo chuỗi](CAPTURE_PROVENANCE_REPORT.md)

## Manifest và audit

Manifest đặt ratios yêu cầu 70/15/15 và seed 42. Strategy, grouping
field và tỷ lệ thực tế là null, cả ba partition rỗng. Phân bố các mã
0–13 từ từng view có trong `release_views[].class_distribution`. Tỷ lệ
lớp lớn nhất/nhỏ nhất khoảng 475,67–502,35. Phân bố Train/Validation/Test
chưa có vì chưa lập split. Dataset fingerprint là SHA-256 của JSON chuẩn
chứa các đường dẫn thành viên và SHA-256 tương ứng.

| Kiểm tra | Kết quả trên split chính thức |
| --- | --- |
| Provenance bắt buộc và unknown lineage | BLOCKED |
| Block ID, hàng trùng, chuỗi trùng | BLOCKED |
| Overlap, group vượt tập, nhãn xung đột | BLOCKED |
| Khớp xuyên cấu hình | BLOCKED |

Các phép kiểm theo partition chưa chạy trên gói thật vì không có
partition hợp lệ. Phép thử cố ý gây leakage trong DATA-04 đã bị từ chối.
Fixture DATA-06 bổ sung các trường hợp trùng hàng, chuỗi, nhãn xung đột và
overlap xuyên cấu hình phải bị bác bỏ. Smoke test đọc 9 block thật qua
bộ đọc opcode, xác nhận cả ba view riêng và view gộp đều fail closed và
không sinh state chính thức.

Xem `data/processed/awid3_feature_fusion/split_manifest.json` và
`split_leakage_report.json`. State 50 dòng ghi `EXPERIMENTAL` được giữ
lại cho kiểm thử tích hợp.

## Bổ sung G2-01 ngày 14/12/2026

[Ba chuỗi Deauth](G2_01_EVIDENCE.json) trùng toàn bộ 114.000 vị trí feature sau ghép. Không chia ba kích thước thành các partition độc lập. Kết quả này không xác định capture. Giữ nguyên seed, tỷ lệ và quyết định BLOCKED. Chưa có audit partition chính thức mới.

## G2 · 2026-12-14

[Đối chiếu G2-02 đến G2-07](DATA_G2_AUDIT_REPORT.md) xác nhận một thành phần overlap Deauth, 0 nhóm nguồn độc lập đã xác minh. G2 BLOCKED. AI chỉ dùng Zenodo v1 ở chế độ EXPERIMENTAL. Chưa có manifest phát hành, thứ tự feature/class chính thức hoặc state TRAIN_ONLY để huấn luyện.
