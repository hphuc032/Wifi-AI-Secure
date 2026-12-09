# Feature Mapping cho AWID3 Feature Fusion, Zenodo v1

Phần Feature Mapping trong yêu cầu bổ sung dùng tên DATA-03. Master Plan
gọi DATA-03 là loader AWID3, DATA-04 là cleaning và DATA-05 là label mapping
và feature schema. Tài liệu giữ nguyên các mã trong Master Plan.

## Bằng chứng và phạm vi xác minh

- University of the Aegean công bố AWID3 gốc dạng PCAP và AWID3-CSV với
  253 feature và một nhãn. [Tài liệu AWID3](https://icsdweb.aegean.gr/awid/awid3)
- Zenodo v1 là gói đã tiền xử lý. `INFO.pdf` trang 1 xác nhận nguồn và đếm
  block theo 13 kịch bản, không chứa header PKL. [Zenodo v1](https://zenodo.org/records/17406710)
- Bài báo, trang 7, mục 3.2, Bảng 2 công bố tập thuộc tính đã chọn. Mục 3.2
  mô tả xử lý kiểu hỗn hợp cho bốn trường, min–max scaling, bỏ timestamp
  và gán nhãn ở cấp block. Bảng thuộc tính không xác lập thứ tự serialize
  của các trục. [Bài báo, trang 7](https://link.springer.com/content/pdf/10.1007/s10207-026-01224-2.pdf#page=7)
- Kiểm kê và profiling xác nhận cùng 17 vị trí ở cả 39 PKL, mỗi vị trí 0–15
  chứa scalar float, vị trí 16 chứa integer. Các giá trị được đọc từ mảng
  object protocol 4 bằng bộ đọc opcode. Kiểu và thứ tự vị trí ổn định giữa
  các nhóm. Không đủ bằng chứng để gắn ngữ nghĩa Wireshark vào từng vị trí.

## Contract 1.0

`data/processed/awid3_feature_fusion/feature_mapping.json` ghi vị trí,
canonical name, original name, loại scalar, min/max quan sát, missing,
cờ gần hằng, bằng chứng và trạng thái. `original_name`, mô tả ngữ nghĩa,
đơn vị và quy ước missing theo trục để trống khi chưa xác minh. Cả 16 cột
dùng kiểu đầu vào numeric cho pipeline. Kiểu lưu trữ float chưa xác định
trường gốc nào là categorical, identifier hoặc derived. Không cột nào
hằng hay bị gắn cờ cardinality cao. Bốn trục 06, 11, 13 và 14 gần hằng
ở cả ba cấu hình. Không có missing hoặc vô cực trong lần đo.
Mọi min quan sát đều bằng 0. Max bằng 1 cho 15 trục và
`1.0000000000000002` cho `feature_02`, giữ nguyên giá trị đã đo.

| Index | Canonical name | Original name | Dtype | Ngữ nghĩa |
| ---: | --- | --- | --- | --- |
| 0 | `feature_00` | null | float64 | UNVERIFIED |
| 1 | `feature_01` | null | float64 | UNVERIFIED |
| 2 | `feature_02` | null | float64 | UNVERIFIED |
| 3 | `feature_03` | null | float64 | UNVERIFIED |
| 4 | `feature_04` | null | float64 | UNVERIFIED |
| 5 | `feature_05` | null | float64 | UNVERIFIED |
| 6 | `feature_06` | null | float64 | UNVERIFIED |
| 7 | `feature_07` | null | float64 | UNVERIFIED |
| 8 | `feature_08` | null | float64 | UNVERIFIED |
| 9 | `feature_09` | null | float64 | UNVERIFIED |
| 10 | `feature_10` | null | float64 | UNVERIFIED |
| 11 | `feature_11` | null | float64 | UNVERIFIED |
| 12 | `feature_12` | null | float64 | UNVERIFIED |
| 13 | `feature_13` | null | float64 | UNVERIFIED |
| 14 | `feature_14` | null | float64 | UNVERIFIED |
| 15 | `feature_15` | null | float64 | UNVERIFIED |

`axis_16` được xác minh riêng bằng kiểu integer, tập mã 0–13,
tính nhất quán trong từng block và quy tắc từ bài báo. Bản JSON giữ mã
gốc và tên lớp từ mục 3.2. `FeatureMapping.to_schema()` bảo toàn thứ tự
và loại nhãn khỏi feature. Pipeline giữ cờ xác minh ngữ nghĩa của schema ở
`False` cho đến khi có manifest thứ tự của tác giả hoặc bằng chứng trực tiếp.

Xem [cách chạy và API](../../src/data/README.md), [bàn giao](DATA_HANDOFF_TO_AI.md)
và [phân bố nhãn DATA-02](REAL_DATA_PROFILING_REPORT.md).
