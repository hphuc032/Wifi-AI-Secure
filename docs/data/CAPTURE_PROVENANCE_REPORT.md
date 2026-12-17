# Capture Provenance cho AWID3 Feature Fusion, Zenodo v1

Phần Capture Provenance trong yêu cầu bổ sung dùng tên DATA-04. Master Plan
dùng DATA-04 cho cleaning, DATA-06 cho split và DATA-08 cho duplicate,
overlap và leakage. Phân tích và audit dưới đây cung cấp bằng chứng cho các
bước đó, không tạo split huấn luyện.

## Trạng thái

| Hạng mục | Trạng thái |
| --- | --- |
| Công cụ kiểm tra provenance và overlap | DONE |
| Định danh capture/session gốc cho từng block | BLOCKED |
| Train/Validation/Test theo capture | BLOCKED |

## Bằng chứng provenance

| Trường | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Bộ dữ liệu nguồn và phiên bản phát hành | VERIFIED | Zenodo v1 xác nhận gói dẫn xuất AWID3. |
| File PKL, chỉ số block và dòng trong block | VERIFIED | Đường dẫn tương đối và tọa độ trong shape mảng, có hiệu lực trong bản phát hành. |
| Nhóm kịch bản AWID3 | INFERRED, độ tin cậy cao | Số thứ tự trong filename và toàn bộ số block theo file khớp bảng `INFO.pdf` trang 1. Một kịch bản có thể gồm nhiều capture. |
| Chiều dài block, cửa sổ trượt và stride | VERIFIED ở cấp phương pháp | Mục 3.2 mô tả chọn mẫu, sắp theo thời gian, chuẩn hóa, bỏ timestamp và trượt nửa block. Kiểm tra chuỗi bên dưới đo trên PKL thật. |
| Tệp CSV/PCAP gốc, capture ID, session ID | UNRESOLVED | Nội dung PKL được phát hành là mảng số, không có khóa tra về file gốc. Tài liệu AWID3 mô tả các dạng dữ liệu gốc. |
| Timestamp, số thứ tự frame hoặc dòng gốc, vị trí bắt đầu/kết thúc trong nguồn | UNRESOLVED | Bài báo xác nhận bỏ timestamp trước tạo block. Không có bảng nối PKL về tọa độ CSV/PCAP gốc. |
| Quan hệ giữa ba cấu hình | INFERRED, độ tin cậy cao ở cấp tập dữ liệu | Chuỗi chứa nhau và overlap theo stride hỗ trợ cách hiểu đây là các cách phân đoạn liên quan. Khớp feature không xác định duy nhất một capture. |

Nguồn đối chiếu được dùng ở các mức trên. [Zenodo v1](https://zenodo.org/records/17406710) ·
[Bài báo, mục 3.2](https://link.springer.com/content/pdf/10.1007/s10207-026-01224-2.pdf#page=7) ·
[AWID3 gốc](https://icsdweb.aegean.gr/awid/awid3)

## Phép đo

Một block là chuỗi 50, 100 hoặc 200 hàng feature đã tiền xử lý. Chỉ số
block và dòng ở mức bản phát hành. Tool đọc từng PKL với bộ đọc opcode,
đối chiếu SHA-256 theo inventory, lưu dấu vân tay hàng vào thư mục tạm và
quét dấu vân tay theo batch. SHA-256 block chính xác gồm nhãn và thứ tự
cột. So khớp giữa độ dài dùng mọi vị trí bắt đầu hợp lệ trong block lớn,
lọc bằng rolling fingerprint rồi xác nhận bằng SHA-256 của chuỗi
dấu vân tay hàng theo thứ tự.

Mẫu số mỗi cặp là toàn bộ số lần xuất hiện của block nhỏ, kể cả block
lặp. Mỗi phép đo đếm một block nhỏ tối đa một lần. Một block nhỏ có thể
khớp cả nhãn giống lẫn nhãn khác nếu có nhiều vị trí chứa. Partial-only
đo tiền tố hoặc hậu tố dài nửa block nhỏ, với điều kiện không có khớp
feature đầy đủ. Near-only yêu cầu tiền tố hoặc hậu tố dài ít nhất 90%,
cũng với điều kiện không có khớp đầy đủ. Hai phép đo chỉ xét đoạn liên
tục từ hai đầu block nhỏ, không phải khoảng cách số hay mọi đoạn con.
Đo stride dùng từng cặp block kề nhau trong cùng tệp, bỏ nhãn vì nhãn
được tính lại cho từng cửa sổ.

## Kết quả toàn bộ 39 PKL

| Hàng/block | Block | Lượt dòng | Cặp kề khớp stride nửa block | Block dư chính xác | Block dư nếu bỏ nhãn |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 85.427 | 4.271.350 | 85.414 / 85.414 ở stride 25 | 0 | 0 |
| 100 | 42.707 | 4.270.700 | 42.694 / 42.694 ở stride 50 | 0 | 0 |
| 200 | 21.347 | 4.269.400 | 21.334 / 21.334 ở stride 100 | 0 | 0 |

Block dư là tổng block trừ số hash khác nhau trong cùng cấu hình.
Các cấu hình vẫn lặp và chồng lấn ở cấp hàng. Đối chiếu mã nhãn theo file
cho thấy mỗi PKL chỉ có mã 0 hoặc mã kịch bản tương ứng, và tổng nhãn
khớp các phân bố DATA-02.

| Nhỏ → lớn | Mẫu số | Toàn chuỗi feature | Cùng nhãn | Khác nhãn | Partial-only | Near-only |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 → 100 | 85.427 | 68.963 (80,73%) | 68.159 (79,79%) | 1.304 (1,53%) | 16 (0,019%) | 3 (0,004%) |
| 50 → 200 | 85.427 | 68.963 (80,73%) | 67.391 (78,89%) | 2.175 (2,55%) | 16 (0,019%) | 3 (0,004%) |
| 100 → 200 | 42.707 | 42.707 (100%) | 42.394 (99,27%) | 522 (1,22%) | 0 | 0 |

Hai cấu hình 100 và 200 có bằng chứng quan hệ mạnh nhất ở cấp chuỗi.
Có 16.464 block 50 trong mỗi phép so sánh không nằm nguyên vẹn trong một
block lớn. Dữ liệu hỗ trợ quan hệ giữa các cấu hình ở cấp phát hành,
còn danh tính frame và capture gốc vẫn chưa xác minh. Khớp giá trị có
thể do cửa sổ dùng lại cùng dòng hoặc do các hàng khác nhau đã được
chuẩn hóa thành cùng bộ feature.

## Audit split

Audit dùng SQLite tạm để kiểm tra cùng tọa độ release, block chính xác,
chuỗi feature bất kể nhãn và mọi đoạn liên tục có độ dài cấu hình. Nó
kiểm tra cả capture/session đã xác minh hoặc source sequence có bằng
chứng nếu các trường này được cung cấp qua API. Vì Zenodo v1 thiếu định
danh gốc, các block thiếu bằng chứng vẫn chặn phê duyệt split theo capture.

Phép thử trên năm assignment thật cố ý lặp block `50_4_attack.pkl#0`
ở Train và Validation, đưa block kế tiếp vào Test và thêm block 0 của
các file số 4 ở cấu hình 100 và 200. Với ngưỡng 25 hàng, audit bác bỏ
phương án này. Kiểm tra phát hiện một block lặp chính xác và ba assignment
xung đột do overlap. Cả năm assignment đều thiếu capture/session gốc.
Các đếm theo phép kiểm có thể cùng áp dụng cho một assignment.
Xem `data/processed/awid3_feature_fusion/leakage_audit.json`.

## G2-01 Deauth, bổ sung 14/12/2026

[Phép đo ba PKL](G2_01_EVIDENCE.json) xác nhận nội dung và tọa độ cục bộ. VERIFIED áp dụng cho hash và cấu trúc đã đối chiếu. INFERRED áp dụng cho quan hệ kịch bản với INFO.pdf và giả thuyết bước nhảy. UNRESOLVED áp dụng cho lineage của mọi block và record. Năm trường source_capture_id, source_session_id, source_sequence_id, source_start_row, source_end_row giữ null. Không dùng frame, epoch, tên file hay vector làm khóa capture.

blocks.jsonl có dataset_id, dataset_version, source_file tương đối, pkl_sha256, block_size, block_index từ 0 và feature_mapping_version. Khi cung cấp CSV, records.jsonl.gz giữ source_file, csv_sha256, record_index logic từ 1 sau header, header_id, label và provenance_status. Hai danh sách độc lập. Chỉ lưu tại máy chạy, không đưa vào manifest nhóm.

## G2 · 2026-12-14

[Đối chiếu G2-02 đến G2-07](DATA_G2_AUDIT_REPORT.md) xác nhận một thành phần overlap Deauth, 0 nhóm nguồn độc lập đã xác minh. G2 BLOCKED. AI chỉ dùng Zenodo v1 ở chế độ EXPERIMENTAL. Chưa có manifest phát hành, thứ tự feature/class chính thức hoặc state TRAIN_ONLY để huấn luyện.
