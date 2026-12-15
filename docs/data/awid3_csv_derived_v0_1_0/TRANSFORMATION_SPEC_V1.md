# Đặc tả biến đổi V1 · DRAFT

AWID3-CSV-DERIVED-v0.1.0 · 1.0.0-draft.1 · đơn vị quan sát là một frame. Phúc duyệt trước khi triển khai. Không có state đã fit. Ba JSON cùng thư mục là nguồn thứ tự cột, thứ tự lớp và phiên bản.

## Đọc dữ liệu và xác định bản ghi

1. So sánh digest archive và manifest với AWID3_RAW_FEATURE_CONTRACT_V1.json. Chỉ sử dụng nguồn bất biến. Duyệt đường dẫn tương đối theo thứ tự byte UTF-8, không lấy thứ tự này làm thời gian. Kiểm size và SHA-256 toàn file trước khi phát bản ghi. Kiểm lại sau đọc, hủy staging nếu đổi.
2. UTF-8 strict, cho phép BOM duy nhất ở đầu file. Dùng Python csv.reader với newline rỗng, delimiter dấu phẩy, quote U+0022, doublequote=true, escapechar=None, skipinitialspace=false, strict=true. Chấp nhận LF và CRLF. Giới hạn đề xuất 8 MiB mỗi record gốc, 4 MiB mỗi field, lỗi vượt trần dừng cả file. Giữ nguyên khoảng trắng, ký tự và thứ tự. Không dùng chức năng tự đổi tên cột trùng hoặc tự nhận NA.
3. Header phải đúng 254 tên theo thứ tự JSON, tên cuối Label. Đối chiếu digest canonical JSON UTF-8 compact, không đổi case, không sửa dns.resp.len.1. Cấm thay bằng danh sách features.txt. Một record logic có thể chứa nhiều dòng vật lý. Đánh số từ 1 sau header, kể cả dòng trắng. Theo dõi offset và độ dài byte gồm terminator gốc, hash nguyên record. Không suy offset bằng cách mã hóa lại CSV.
4. Xác minh ledger trước khi kiểm chiều từng dòng. Bốn bản ghi trắng đã ghim được tính đúng một lần trong 310. Chỉ cách ly khi ID, vị trí, bytes, nhãn và snapshot cùng khớp. Với dòng trắng đúng pin, xem token nhãn rỗng để đối chiếu ledger, không chèn 254 giá trị. Dòng bất thường khác, checksum sai, ledger sót/thừa, label không biết hoặc sai chiều làm dừng phát hành. Không xuất payload, khóa hay token nhạy cảm vào log.

## Ba biên dữ liệu

- Source CSV gồm 253 trường và Label. Chỉ loader offline được đọc Label. Không chuyển vector 253 trường vào inference.
- Raw V1 gồm đúng 9 trường theo baseline_raw_order. Không nhận Label, ID hay trường thừa. Mỗi hàng kèm khóa bên ngoài ma trận. Cấm tự sắp lại header sai. Inference tương lai chỉ được phép nhận khi đã có phiên bản contract riêng.
- Prepared V1 gồm đúng 71 cột theo prepared_order, float64 little-endian, hữu hạn, thứ tự hàng không đổi. Phải có schema digest, state digest, feature order digest và provenance cùng phiên bản. Kiểm tra chúng trước khi dùng. Raw transform đúng một lần. Prepared không transform thêm. Không tự đoán mode từ chiều.

## Phép chiếu đề xuất

| Raw | Điều kiện | Prepared, index từ 0 |
|---|---|---|
| frame.len | số nguyên 1..4294967295 byte | 0 |
| wlan.duration | giá trị nguyên 0..65535 từ dissector, không suy đơn vị cho mọi subtype | 1 |
| wlan.fc.type và wlan.fc.subtype | type 0..3, subtype 0..15 | 2..65 |
| wlan.fc.frag, wlan.fc.moredata, wlan.fc.protected, wlan.fc.pwrmgt, wlan.fc.retry | giá trị 0 hoặc 1 | 66..70, theo đúng thứ tự trên |

Chỉ nhận chuỗi ASCII theo biểu thức toàn chuỗi [0-9]+. Chuyển cơ số 10 rồi kiểm miền trước khi cast. Không strip hoặc làm tròn. Ô rỗng là missing. Token NA, null, NaN, Inf, chuỗi ghép, hex, nhiều giá trị và số ngoài miền là không hợp lệ cho baseline. Không quy missing về 0. Tách hàng thiếu hoặc sai khỏi pool, ghi reason và số lượng, yêu cầu review tỷ lệ loại trước khi release. Với inference, từ chối cả batch lỗi trước prediction. Cột ngoài baseline không được suy ra token đặc biệt. Nếu mở rộng phải duyệt grammar theo cột, tuyệt đối không tách dấu trừ của số âm theo phỏng đoán.

Mã hóa cặp bằng k = 16 × type + subtype. Đặt đúng một trong 64 cột fc_pair_00…fc_pair_63 bằng 1 tại 2+k, còn lại 0. Ví dụ type=2 và subtype=8 đặt fc_pair_40 tại index 42. Đây là miền cố định của hai trường bit, không phải vocabulary học từ dữ liệu. Cặp hợp miền nhưng chưa gặp trong TRAIN vẫn có vị trí, đánh dấu ngoài hỗ trợ trong báo cáo giám sát. Không tự mở thêm cột. Theo dõi subtype dự trữ trước khi duyệt.

## Fit và lưu state cho Wave 2

Sau khi duyệt split, chỉ tính min và max của hai cột đầu trên TRAIN đủ điều kiện. Dùng float64, thứ tự phép toán (x−min)/(max−min). Nếu max=min, xuất 0 và báo drift khi gặp giá trị khác. Không clip ngoài miền TRAIN. Cột one-hot và cờ giữ nguyên. Dùng chung phép đổi này giữa classifier để so công bằng và ổn định đầu vào FFN. Nhánh Isolation Forest dùng state riêng từ Normal TRAIN. Nếu sau này thử RF/XGBoost không scale phải version hóa riêng. Không fit trên Validation, Test, batch replay hay khi resume.

y là int64 theo LABEL_POLICY_V1.json, không sort lại tại runtime. Missing class trong TRAIN chặn classifier toàn bộ taxonomy. Score theo class_order. Class confidence nullable nếu chưa calibration. Không dùng anomaly score làm confidence.

Lưu state JSON chứa release ID, contract version và hashes, Train fingerprint, digest split, scope TRAIN_ONLY, selector, sample count, ordered names, min/max, constant mask, phiên bản thư viện, code SHA và seed. Canonical JSON UTF-8, sort_keys=true, ensure_ascii=false, separators không khoảng trắng, allow_nan=false, không BOM hoặc newline khi hash đối tượng. Hash file riêng trên byte thực. Từ chối key trùng hoặc version không hỗ trợ. Lưu X dạng NPY số C-order little-endian, không object, allow_pickle=false. Đọc lại và so từng byte với output gốc trên cùng môi trường đã khóa.

Căn cứ [Interface Contract](../../INTERFACE_CONTRACT.md), [phòng leakage](../DATA_LEAKAGE_PREVENTION.md), [AI-00](../../ai/AI-00_PROBLEM_DESIGN.md) và [replay hiện hành](../../app/APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md). Không thay đổi wire contract hiện có.
