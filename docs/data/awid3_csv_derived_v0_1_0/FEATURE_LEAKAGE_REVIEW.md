# Rà soát rò rỉ và chất lượng · DRAFT

AWID3-CSV-DERIVED-v0.1.0 · Wave 1 · 15/12/2026. Đề xuất mô hình phân loại từng frame. Không thực hiện chọn biến theo tương quan nhãn.

## Toàn snapshot và phạm vi khảo sát

| Đại lượng | Kết quả | Phạm vi |
|---|---:|---|
| CSV / thư mục kịch bản | 745 / 13 | Tổng hợp manifest V1 đã xác minh |
| Số cột | 253 + Label | Header tạm, 254 tên duy nhất |
| Record logic | 36.962.899 | Tổng số đếm theo từng file |
| Normal / nhãn tấn công được đề xuất giữ | 30.387.099 / 6.526.404 | Trước kiểm tra đủ điều kiện |
| Quarantine | 49.396 | 43.456 SDDP, 5.630 Kr00K và 310 rỗng, gồm 4 dòng trắng |
| Candidate | 36.913.503 | Không phải số hàng được phép train |

LABEL_POLICY_V1.json liệt kê đủ 17 token gốc, kể cả chuỗi rỗng. Không sửa RogueAP theo tên thư mục. Quyết định [G2-01 nội bộ](https://github.com/hphuc032/Wifi-AI-Secure/pull/35#issuecomment-7726465760) có hiệu lực sau [bản pin lịch sử](../G2_INTERNAL_V1.json). Đã băm lại ZIP nguồn và đối chiếu manifest, header và ledger. Chưa xác nhận hash độc lập từ publisher. Không tuyên bố có bản dataset đã lọc.

Ngày khảo sát, lấy đường dẫn đầu tiên theo thứ tự từ điển trong mỗi scenario, so SHA-256 rồi đọc 1.024 record đầu sau header, bỏ thành viên ledger. Cả 13.312 hàng đều ngoài ledger. Danh sách file, SHA và thống kê lexical từng cột trong AWID3_RAW_FEATURE_CONTRACT_V1.json. Mẫu thiên về đầu file, không ước lượng phân phối toàn bộ. Tên loại thể hiện cách hiểu trường, không đảm bảo ô CSV là scalar. Độ tin cậy chỉ áp dụng cho nghĩa field, không xác nhận ý định publisher. Unit null khi không áp dụng hoặc chưa đủ bằng chứng.

- 220/253 cột có ít nhất một ô rỗng, 54 cột hoàn toàn rỗng. 2.771.578 ô rỗng trong 3.367.936 ô feature. Chuỗi rỗng khác với số 0 và chưa chắc là dữ liệu lỗi. Không có ô rỗng trong chín trường đề xuất của mẫu.
- Băm SHA-256 trên JSON array các chuỗi nguyên thứ tự, Python json.dumps mặc định, đếm lần lặp sau lần đầu. 0 trùng nguyên hàng, 0 trùng vector 253 trường, nhưng 12.623 lần lặp trên 9 trường baseline, chỉ 689 tổ hợp. Không loại frame theo vector rút gọn. Full-row fingerprint chứa bộ đếm và thời gian nên có thể che trùng nội dung. Số trùng toàn bộ dataset và số hàng có nhãn mâu thuẫn chưa đo.
- Kiểm tra trước ở G2-02, RECONSTRUCTION_LOGS/timing.json, cho thấy Deauth_32 có 6 epoch cho 26.472 hàng, cặp epoch/relative còn 25 lần lặp. Không dùng thời gian làm khóa duy nhất.
- 246 tên khớp chính xác registry TShark 4.4.8, sáu trường lịch sử tra theo Wireshark DFRef. dns.resp.len.1 chưa rõ nguồn hậu tố. Không gộp vào dns.resp.len. Tên trong header có giá trị cao hơn alias suy đoán. [AWID3](https://icsdweb.aegean.gr/awid/awid3), read_me.pdf trang 1–2, [Wireshark WLAN](https://www.wireshark.org/docs/dfref/w/wlan.html), [Frame](https://www.wireshark.org/docs/dfref/f/frame.html). Xuất trường từ pcaps có thể phụ thuộc giải mã và phiên bản thiết bị.

## Quyết định theo rủi ro

| Rủi ro | Quyết định và cách kiểm tra |
|---|---|
| Label trực tiếp, file, scenario, ordinal | Chỉ dùng target và lineage trong bảng riêng. Projection theo whitelist, từ chối cột thừa hoặc sai thứ tự. |
| ID, MAC/BSSID, IP, ports, DNS, session, nonce, payload và key | Không đưa vào baseline hoặc log plaintext. Có thể học thuộc thiết bị, người dùng hoặc cấu hình lab. |
| Đồng hồ tuyệt đối, TSF, số frame, thời gian tương đối | Tách làm metadata có kiểm soát. Không dùng trạng thái tương lai, HTTP next frame, kết quả reassembly, cờ phân tích hồi cứu. |
| Shortcut định nghĩa tấn công | AWID3 gán nhãn bằng filter. Type/subtype có thể gần trực tiếp phản ánh Deauth/Disas. So baseline và biến thể bỏ cặp sau phê duyệt, báo riêng từng lớp và giới hạn học lại rule. Không coi đây là bằng chứng phát hiện xâm nhập. |
| Mất thông tin | Baseline MAC khó phân biệt nhóm ứng dụng, gồm SQL injection và website spoofing. Không bù bằng URI, tên host hay payload. Đánh giá recall từng lớp và độ phủ trước khi mở rộng. |
| Hằng, near-constant, đồng tuyến | frag luôn 0 trong mẫu. Trên TRAIN kiểm unique, top share ≥99,9%, trùng chính xác, Spearman tuyệt đối ≥0,98 giữa biến số, đối chiếu radiotap với wlan_radio. Chỉ gắn cờ review. Không tự xóa cột hằng one-hot hoặc đổi chiều. |
| Missingness, cardinality | Không sử dụng mask hiện diện ứng dụng làm shortcut. Kiểm tra tỷ lệ thiếu, số token và token mới trên TRAIN. Cấm dictionary tự mở rộng hoặc one-hot chuỗi tự do. |
| Inference tương lai | Chỉ dùng trường biết tại frame đến, không yêu cầu payload đã giải mã. Kiểm lại tính khả dụng khi adapter nhận traffic khác. Lỗi trường bắt buộc phải hiện rõ. |

Quyết định từng trường nằm trong AWID3_MODEL_FEATURE_CONTRACT_V1.json. Tổng cộng 9 INCLUDE_CANDIDATE, 220 EXCLUDE, 23 DEFER và 1 UNKNOWN. Chỉ INCLUDE_CANDIDATE xuất hiện trong baseline. Baseline gồm 9 trường, 71 cột số. Ứng viên mở rộng chưa bật gồm wlan.fc.ds (hướng liên kết), wlan.fc.order (ý nghĩa phụ thuộc loại frame) và radiotap.datarate (phụ thuộc PHY, thiếu 924 hàng mẫu). Không nhận dbm_antsignal khi còn dạng nhiều giá trị. Chỉ xét bổ sung sau audit TRAIN, phê duyệt bản schema mới và kiểm Validation. Không dùng Test để điều chỉnh bất kỳ quyết định nào.

Xem [chiến lược chia](SPLIT_STRATEGY_PROPOSAL.md) và [quy tắc dữ liệu](../DATA_LEAKAGE_PREVENTION.md). Log dẫn nguồn nội bộ nằm trong reports/G2-FINAL-HANDOFF/01-archive-inventory, reports/G2-INTERNAL-ACCEPTANCE-V1 và reports/G2-02-RECONSTRUCTION-HANDOFF. Không đưa evidence thô vào Git.
