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
