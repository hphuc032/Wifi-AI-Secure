# G2-01 — Hợp đồng reconstruction Deauth v1

G1/G2 BLOCKED. Chỉ kiểm tra cấu trúc và chuẩn hóa tọa độ nội bộ. Không tạo Group Manifest, split, fit hay training. Theo bên bàn giao, ZIP cũ bị cắt ở SQL_Injection_30.csv. Chưa biết vị trí các file 4–9. Tách riêng bản tải mới, kiểm kê lại và duyệt SHA trước khi cập nhật cấu hình. Không dùng SQL Injection trong pilot này.

## Chạy từ gốc repo với Python 3.11+ (PowerShell)

Giải nén handoff nguyên trạng. Thư mục PKL chứa đúng một bản mỗi file 50_1_attack.pkl, 100_1_attack.pkl và 200_1_attack.pkl, có thể ở thư mục con. Chọn thư mục output chưa tồn tại ngoài repo.

```powershell
python -m src.data.g2_pilot --handoff D:\g2-01-handoff --pkl-root D:\zenodo --csv-root D:\AWID --out D:\pilot-deauth-01
```

D:\AWID là cha của CSV. Bỏ --csv-root để chỉ kiểm metadata và PKL. Bốn SHA-256 trong PINS khóa cấu hình theo handoff 12/12/2026. CSV dùng utf-8-sig, strict, record logic từ 1 sau header. Kiểm hash, header, width, số dòng và phân bố nhãn trên 33 file. Sai dữ liệu thì dừng, mã 2. Không ghi đè output. Gửi report.json và git rev-parse HEAD, giữ blocks.jsonl và dữ liệu gốc tại máy. Không commit output.

## Kết quả tham chiếu và phạm vi

Chạy không CSV trên ba PKL đã đối chiếu hash. B=50/100/200 có 4559/2279/1139 block. So bằng số chính xác 16 trục ở mọi nửa cửa sổ kề, nối thêm nửa sau, rồi so toàn chuỗi giữa ba B. Cả ba cho 114000 vị trí giống nhau. Nhãn 0/1 phải đồng nhất trong từng block, có thể đổi ở biên do propagation. structural PASS chỉ xác nhận các kiểm tra này. CSV VERIFIED_COPY chỉ xác nhận bản sao theo inventory.

Khóa block là (pkl_sha256, source_file, block_size, block_index từ 0). Offset j*B/2 chỉ nằm trong chuỗi ghép thử. Khóa CSV là (sha256, path, record 1-based). Không suy capture từ tên file, frame hoặc epoch. Giữ năm trường source_* về capture/session/sequence/start/end null. candidate_count và rejected_rows null nghĩa là chưa chạy matching.

## Điều kiện triển khai bước nối CSV

1. Nhận manifest có phiên bản, SHA và bằng chứng độc lập cho thứ tự 16 trục, parser, missing, multi-value, bảng mã, dtype, min/max và chính sách cột hằng. Không fit lại trên CSV hiện có.
2. Cần danh sách record được chọn theo thứ tự, quy tắc sampling, tie-break, ranh giới, tail và propagation. Yêu cầu ví dụ đã xác minh gồm khóa CSV, vector, khóa block và hash kỳ vọng.
3. So từng trục, tách số khớp đủ 16 và khớp một phần. Kiểm nhãn sau propagation riêng. Đếm ứng viên dòng, kiểm thứ tự toàn chuỗi, mọi block và hai biên. Dừng khi sai hash, mapping hoặc sequence. Không có hoặc nhiều ứng viên đều UNRESOLVED. Ngay cả khớp duy nhất vẫn cần đối chứng capture/session trước khi duyệt lineage.

## Kiểm định sau PR #24, ngày 14/12/2026

[Trích xuất kết quả đã chạy](G2_01_EVIDENCE.json) giữ các hash, số lượng và trạng thái. Danh sách CSV được rút gọn thành tổng số file và record. Dùng lệnh phía trên không có --csv-root để tái lập trên Linux, CPython 3.12.14. Pilot dùng thư viện chuẩn và module DATA của repo. Hash blocks.jsonl trên Linux khớp từng byte giữa hai lần kiểm tra. Khi so trên hệ điều hành khác, lưu ý khác biệt ký tự xuống dòng.

| Phạm vi | Kết quả |
|---|---|
| Implemented | Kiểm hash bốn JSON trước và sau, nối inventory với provenance và header, xác thực mapping và inventory Zenodo theo ma trận |
| Verified with metadata | 58 mục, 2.830.645 record khai báo, một lỗi độ rộng. Chọn 33 Deauth với 1.626.469 record. Không đọc CSV gốc trong lần chạy này |
| Tested with fixture | CSV có trường nhiều dòng, header, số lượng, nhãn, thay đổi hash, lỗi PKL, trục nhãn, overlap, sequence, output đã có và thu hồi file tạm |
| Verified with real data | 3 PKL Deauth, 7.977 block, 7.974 cặp kề khớp đủ 16 feature. Mỗi B có một ranh giới đổi nhãn. Không yêu cầu nhãn của hai cửa sổ kề trùng nhau |
| Inferred | Bước nhảy B/2 phù hợp với dữ liệu. Không biết offset gốc |
| Blocked | CSV–PKL, capture/session, split, state chính thức và handoff huấn luyện |

### Bằng chứng cần bổ sung trước khi chạy matching

| Điều kiện | Phần còn thiếu |
|---|---|
| 1–2. Trục và parser | Thứ tự serialize có xác nhận và parser của nhóm tạo PKL. Header CSV và Table 2 chỉ cung cấp trường ứng viên |
| 3–5. Missing, multi-value, encoding | Token null, thứ tự loại dòng, quy tắc tách/chọn giá trị, bảng token và giá trị chưa biết |
| 6–9. Dtype và biến đổi | Độ chính xác lúc chuyển kiểu, công thức, phạm vi fit, extrema, rounding, clipping và xử lý cột hằng. Float đầu ra không xác định các bước này |
| 10–11. Sampling và tie-break | Danh sách nguồn có hash, chỉ số được chọn hoặc RNG tái lập, thứ tự file và thứ tự ổn định khi epoch bằng nhau |
| 12–14. Window, tail và label | Điểm bắt đầu/reset, nối qua file, bỏ hoặc đệm phần dư và quy tắc ưu tiên nhãn trong block hỗn hợp |

### Quy ước đối chiếu sau khi đủ bằng chứng

Đây là thiết kế chưa chạy. Chỉ lập chỉ mục trên record đã chuyển đổi theo bằng chứng của tác giả. Với mỗi vector lưu tập khóa CSV ứng viên, số ứng viên trước và sau kiểm tra trình tự, mặt nạ 16 trục bằng nhau và kết quả nhãn riêng. Không loại bỏ ứng viên trùng giá trị ở vị trí khác. Xác minh lại từng scalar sau tra cứu hash.

- EXACT MATCH khi đủ 16 trục bằng nhau trên một ứng viên duy nhất. Đây chỉ là kết quả feature.
- PARTIAL MATCH khi chỉ có khớp một phần (1–15 trục). Không nâng cấp theo độ giống hay nhãn.
- NO MATCH khi đã kiểm hết tập nguồn xác thực và không trục nào khớp trên ứng viên hợp lệ.
- UNRESOLVED khi thiếu bằng chứng, chưa chạy hoặc nhiều ứng viên cùng khớp không phân biệt được. Chưa chạy thì số ứng viên là null.

Đối chiếu chuỗi theo manifest dòng đã chọn, không ép các dòng CSV liền nhau sau sampling. So mọi offset chồng lấn, hai biên, tail, thứ tự và nhãn sau propagation ở từng B. Nếu sai, dừng xác nhận chuỗi và giữ kết quả trục riêng. Chỉ chấp nhận nguồn capture khi có liên kết độc lập đến capture/session.

## G2 · 2026-12-14

[Đối chiếu G2-02 đến G2-07](DATA_G2_AUDIT_REPORT.md) xác nhận một thành phần overlap Deauth, 0 nhóm nguồn độc lập đã xác minh. G2 BLOCKED. AI chỉ dùng Zenodo v1 ở chế độ EXPERIMENTAL. Chưa có manifest phát hành, thứ tự feature/class chính thức hoặc state TRAIN_ONLY để huấn luyện.
