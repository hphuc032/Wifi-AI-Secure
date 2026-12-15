# Chiến lược chia dữ liệu · PROPOSED

AWID3-CSV-DERIVED-v0.1.0 · Chưa tạo partition, chưa fit hoặc nghiệm thu G2.

## Quyết định hiện tại

**0 nhóm capture/session độc lập đã xác minh.** Không khả thi để tuyên bố đánh giá độc lập theo capture. [AWID3](https://icsdweb.aegean.gr/awid/awid3) và read_me.pdf trang 1–2 mô tả xuất packet, gán nhãn và cắt shard khoảng 50.000 hàng. Không xác định quan hệ một-một giữa shard, scenario và capture. Báo cáo INDEPENDENT_GROUP_FEASIBILITY.md trong G2-INTERNAL-ACCEPTANCE-V1 ghi cả 732 biên theo thứ tự thử có frame tăng 1, 38 biên epoch lùi dù relative tăng. Đây là dấu hiệu nên giữ liên kết, không phải chứng minh độc lập hoặc thứ tự vật lý. ID SMB/TLS không phải capture ID.

## Đường chính thức khi có bằng chứng

1. Yêu cầu manifest publisher hoặc log xuất từ PCAP có checksum, capture ID, timebase và session boundaries. Mỗi khoảng ghi source SHA và ordinal đầu/cuối, PCAP SHA, packet range, lý do lọc, nguồn xác minh, tình trạng chồng lấn và reviewer. Chưa chứng minh được thì để null, không cấp ID từ tên. Dữ liệu không có provenance bị giữ ngoài partition chính thức, báo rõ độ phủ. Thiếu lớp hoặc lineage bắt buộc thì dừng.
2. Dựng đồ thị liên kết trước chia. Hợp nhất shard cùng capture, session, các view của cùng packet, đoạn giao hoặc chuỗi trùng xác nhận. Lưu bằng chứng cho từng cạnh. So record hash 253 trường không Label, fingerprint packet có cơ sở và chuỗi liền nhau. Không suy duplicate từ 9 biến rút gọn. Đánh dấu xung đột nhãn để review, không tự sửa. Mọi thành phần liên thông ở đúng một partition. Trường hợp liên kết chưa phân giải phải cách ly hoặc dừng.
3. Mục tiêu đề xuất 70/15/15 theo số hàng, seed 42, cố định phiên bản thuật toán. Sắp component theo số hàng giảm dần, hòa thì theo SHA-256 của JSON [seed,component_digest]. Phân bổ nguyên nhóm bằng cách tối thiểu hóa tổng sai lệch tuyệt đối theo lớp và kích thước đã chuẩn hóa theo tổng tương ứng. Ưu tiên ràng buộc cứng, hòa chọn TRAIN, Validation, Test theo thứ tự. Không tìm seed theo điểm model. Nếu không đạt thì lập biên bản infeasible, không chia nhỏ nhóm. Nếu mục tiêu thời gian, duyệt riêng protocol forward-only, toàn bộ nhóm TRAIN kết thúc trước Validation và Test trên timebase đã xác nhận.
4. Yêu cầu đủ lớp cho huấn luyện và đánh giá 14 lớp. Kiểm trước mỗi lớp có ít nhất ba component độc lập chứa lớp đó, điều kiện cần nhưng chưa đủ. Nếu không đạt, không oversample Validation/Test, không âm thầm bỏ lớp. Báo bảng số nhóm, số bản ghi, tỷ lệ và sai lệch theo từng lớp. Đề nghị thu thập bổ sung hoặc thu hẹp câu hỏi nghiên cứu có phê duyệt.
5. Manifest bất biến chứa dataset ID, snapshot, schema/label/policy hashes, source record IDs, group/component IDs, bằng chứng và status, partition, code SHA, seed, phiên bản, số hàng và class counts. Hash tập ID đã sắp xếp và manifest. Tách quyền đọc Test. Ghi lại quyết định loại hàng trước khi khóa. Không dùng fingerprint TRAIN để suy diễn tính độc lập.

## Chặn leakage và nghiệm thu

Chạy bảy kiểm tra block hoặc đơn vị quan sát, exact rows, exact sequences, overlapping sequences, group integrity, conflicting labels và cross-configuration. Thêm required provenance và unknown lineage. Đối chiếu [DATA G2 audit](../DATA_G2_AUDIT_REPORT.md). Với frame-level dùng record ID thay cho block ID, kiểm chuỗi chồng lấn trên các đoạn nguồn. Nếu không áp dụng phải được Phúc duyệt và ghi lý do, không coi null là pass. Chặn release khi còn vi phạm hoặc chưa đo. Không sinh cửa sổ xuyên partition nếu mở rộng sau này.

Fit selector, scaler, encoder, cân bằng và hyperparameter search chỉ bên trong TRAIN, dùng Validation để chốt cấu hình và ngưỡng. Với Isolation Forest, fit cả state và model trên Normal TRAIN, chọn ngưỡng từ Normal Validation theo FPR budget đã duyệt, không thay theo Test. Giữ tách biệt anomaly score và xác suất phân lớp. Chốt model, state, nhãn, ngưỡng và policy trước AI-13. Test độc lập chỉ mở cho đánh giá cuối, không quay lại sửa pipeline theo kết quả.

## Phương án thăm dò nếu không có capture manifest

Chỉ sau khi nhóm duyệt ngoại lệ. Trong mỗi chuỗi có bằng chứng liên tục cục bộ, giữ thứ tự ordinal gốc đã kiểm, lấy 80% đầu để phát triển, 20% cuối để kiểm tra nội bộ. Không tạo Test. Bỏ vùng đệm hai phía ít nhất 1.024 frame hoặc lớn hơn cửa sổ/ngữ cảnh tối đa nếu có. Đây là tham số đề xuất, không đảm bảo hết tự tương quan. Không nối shard thiếu bằng chứng. Kiểm trùng và chồng lấn, bỏ khỏi thí nghiệm các chuỗi chưa giải quyết được ties, biên hoặc xung đột. Khóa quy tắc trước xem điểm. Nếu thiếu lớp hoặc không còn dữ liệu đủ dùng thì dừng ở kiểm thử loader. Chỉ báo cáo khả năng tái lập nội bộ trong chuỗi, không gọi là capture-independent, không thay thế G2.
