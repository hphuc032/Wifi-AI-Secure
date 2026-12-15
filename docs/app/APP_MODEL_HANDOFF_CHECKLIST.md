# APP-FINAL-04B — Checklist bàn giao model CSV-derived

**M2 synthetic: NOT VERIFIED. Model dữ liệu thật: BLOCKED.** Checklist đề xuất cho XGBoost EXPERIMENTAL tại baseline APP `c3d2806e98c13e647cd62b4463598c5ff20d27b0`. Xem [kế hoạch và các điểm không tương thích](APP_CSV_DERIVED_INTEGRATION_PLAN.md). Chưa có kết quả chạy CSV-derived trong tài liệu này. Các ô trống cần bằng chứng và người duyệt. Không dùng ZIP synthetic 16 cột để điền.

## A. Điều kiện nhận hồ sơ

Mỗi mục cần owner, mã release, revision, tham chiếu bằng chứng bất biến, SHA-256, ngày duyệt và phạm vi sử dụng. Thiếu bằng chứng hoặc chưa được phép thực thi → BLOCKED. Sai digest, sai liên kết hay kết quả mâu thuẫn → FAIL, cách ly gói. Không nạp model để thử khắc phục sai lệch. PASS kỹ thuật chỉ áp dụng cho đúng tổ hợp đã kiểm.

### M2 synthetic — hai quyết định riêng, đều NOT VERIFIED

AI báo hai gói XGBoost `m2-xgb/v1` cho 9 Raw → 71 Prepared. APP chưa kiểm tra file. Đây là tiêu chí đề xuất, không phải khai báo schema của gói. Lập biên bản riêng cho từng task. Không chuyển PASS, state, oracle hay ngưỡng từ task này sang task kia.

- [ ] Nhận định danh task, publisher, revision, SHA-256 gói hoặc manifest qua kênh độc lập cho từng model. Đối chiếu inventory, SHA-256 byte model, state, contracts, mapping, CSV và oracle trước decode. Không dùng checksum tự khai trong gói làm gốc tin cậy.
- [ ] Kiểm format/version chính xác, family XGBoost, tên và version model, task và provenance synthetic với hồ sơ đã ghim. Từ chối thiếu, sai version hoặc tráo gói binary/multiclass. Chỉ qua loader được duyệt mới kiểm fingerprint model sau nạp. Không fallback sang loader 16 cột.
- [ ] Nhận state và chứng cứ fit synthetic, phiên bản transform, selector, release_id, split_digest, code SHA, seed và SHA-256 state. [Wave 2](https://github.com/hphuc032/Wifi-AI-Secure/blob/efa1671fdcce3775100fed3fb7992b0ea1e7485a/src/data/awid3_csv_derived/README.md) giới hạn `fit_train` ở TRAIN synthetic, scope SYNTHETIC, selector ALL hoặc NORMAL_ONLY. Xác minh lựa chọn thực tế của từng bundle, không tự fit hay suy selector từ task. Không dùng làm bằng chứng TRAIN_ONLY dữ liệu thật.
- [ ] Kiểm đủ N hàng Raw, Prepared, label và vector AI cùng ordinal. AI báo N = 257, cần đếm lại sau khi nhận. Nếu đúng, chạy 256 + 1 cho từng mode và task, so hàng 255/256 theo index từ 0, retry lô cuối, kiểm không trùng hoặc mất hàng. Nếu thiếu thì chặn nghiệm thu biên này.

| Task | Điều kiện riêng trước nghiệm thu | Ca từ chối |
|---|---|---|
| Binary | Yêu cầu quy tắc ánh xạ nhãn nguồn sang hai lớp, class_order, positive label, biểu diễn xác suất và quy tắc quyết định gồm threshold, chiều so và xử lý bằng ngưỡng nếu áp dụng. Nếu một xác suất mỗi hàng, xác nhận lớp đích và shape N hay N×1. Nếu N×2, đối chiếu cả hai cột theo thứ tự khai báo. | Thiếu lớp đích, đảo cột, sai shape hoặc thiếu rule. Không tự chọn 0,5, suy cột bù hay ép argmax. |
| Multiclass | Kiểm K và class_order theo contract task, mapping code ↔ label và quy tắc quyết định. Xác minh từng cột N×K và nhãn, kể cả khi đổi cột không đổi lớp thắng. Chỉ yêu cầu N×14 nếu contract M2 xác nhận đủ 14 lớp. | Thiếu/thừa lớp, sai thứ tự, dùng order binary hoặc sai số vượt tolerance được duyệt. |

### DATA — Hoàng Phúc · dữ liệu thật BLOCKED

- [x] Xác minh công bố nhánh `feature/data-awid3-csv-derived-wave2` tại [efa1671fdcce3775100fed3fb7992b0ea1e7485a](https://github.com/hphuc032/Wifi-AI-Secure/commit/efa1671fdcce3775100fed3fb7992b0ea1e7485a). Chỉ xác nhận publication.
- [ ] Nhận quyết định nghiệm thu DATA, dataset release ID và snapshot ID. Gắn provenance nguồn, digest các file, cách tái lập dòng nguồn và hạn chế chia sẻ.
- [ ] Sequence được xác minh bằng báo cáo có đơn vị thời gian, timezone, quy tắc sắp thứ tự và xử lý ties, discontinuity, overlap, ranh giới shard. Ghi rõ mức xác minh capture/session. Nếu không có nhóm độc lập thì ghi đúng giới hạn, không dùng shard thay capture.
- [ ] Chờ phê duyệt temporal split và manifest gắn snapshot. Đánh giá thăm dò chỉ dùng Train/Validation, không tạo hoặc sử dụng Test. Kiểm biên thời gian, gap nếu cần, ID từng partition, số hàng, phân bố lớp, leakage và overlap. Không random split hoặc tự xóa duplicate.
- [ ] Raw Feature Contract đã duyệt. Phân biệt CSV nguồn và tập cột inference được chiếu ra. Yêu cầu tên theo thứ tự, kiểu logic và biểu diễn CSV, miền hợp lệ, null/sentinel, encoding, header, quoting, quy tắc từ chối, ví dụ hợp lệ và lỗi. Không tự thay dữ liệu lỗi thành 0.
- [ ] Model Feature Contract đã duyệt cùng AI. Chốt chiều, tên và thứ tự Prepared, dtype, cách biến đổi từng cột, vocab và giá trị lạ, quy tắc scaling và hằng số. 9/71 là ứng viên, không phải cơ sở tự tạo manifest. Cấm label, metadata định danh, timestamp hoặc trường provenance ngoài danh sách được duyệt đi vào model.
- [ ] Mapping nhãn có version/digest, code ↔ canonical label, chính sách lớp thiếu và Normal nếu có. 14 lớp là baseline đề xuất. Không dùng mapping axis_16 hoặc thứ tự lớp từ dự án cũ chỉ vì cùng cardinality.
- [ ] TRAIN_ONLY state, format/version, digest, cấu hình, code SHA, Train fingerprint, thuật toán tính fingerprint và số hàng fit. Đối chiếu fingerprint với partition Train của split đã ký duyệt. Mô tả API transform không fit và test chứng minh chỉ dùng Train khi fit. Không đổi nhãn state EXPERIMENTAL thành TRAIN_ONLY.

### AI — Quốc Đạt · model dữ liệu thật BLOCKED

- [ ] Quyết định cho phép train riêng, run ID và liên kết cùng dataset release, split digest, Train fingerprint, Raw/Prepared contracts, mapping, state. XGBoost là ứng viên thử nghiệm. Chưa phê duyệt train dữ liệu thật thì chỉ nhận đặc tả, không yêu cầu tạo model.
- [ ] Gói XGBoost đã fit được phép bàn giao. Có model name/version, family, config, code SHA, seed, dependency versions, Python/platform, native format và phiên bản loader an toàn. Có quy tắc từ chối family/version khác trước decode. Không unpickle file không tin cậy.
- [ ] Công bố SHA-256 byte export và fingerprint model sau nạp do AI định nghĩa, kèm cách xác minh qua API công khai. Ghi rõ feature order của model chính là Prepared order, class_order tường minh theo cột xác suất và quy tắc chọn label khi hòa.
- [ ] Bàn giao cặp CSV Raw và Prepared đã duyệt có cùng N hàng, digest từng file, quy ước index và ID đối chiếu ngoài features. Bao gồm hàng trùng, lớp khác nhau và ca biên batch. Chỉ dùng dữ liệu được phép trong môi trường APP.
- [ ] Oracle tạo độc lập trước đường replay APP, gồm label, model_name, model_version và vector xác suất cho mỗi hàng theo class_order. Ghi provenance, môi trường nguồn, digest, quy ước precision và sai số được duyệt trước. Không tự sinh expected từ model đang test. Ngưỡng cũ atol 1e-6, rtol 0 chỉ là tiền lệ synthetic.
- [ ] Nêu rõ trạng thái calibration, giá trị confidence nullable và anomaly nếu có. Nếu không có calibration được duyệt thì confidence null. Điểm anomaly, chiều so ngưỡng, version và threshold tách khỏi xác suất phân lớp. Không tạo severity tự động nếu chưa có AlertPolicy được duyệt.

## B. Quy tắc version và trust boundary đề xuất

Các nhóm thông tin dưới đây là điều kiện review, chưa phải tên trường bắt buộc trên HTTP hay thay đổi cho manifest PR #36.

| Nhóm version | Thông tin pin và quy tắc tương thích |
|---|---|
| Profile và container | Duyệt riêng format, adapter và task. Từ chối version không hỗ trợ, không suy từ shape, không tự fallback. Execution EXPERIMENTAL độc lập với scope fit SYNTHETIC hoặc TRAIN_ONLY theo nguồn. |
| Chuỗi DATA | Release → snapshot → sequence evidence → split manifest → Train fingerprint → preprocessing state. Mỗi cạnh có digest đối chiếu. Phiên bản Raw và Prepared độc lập, liên kết cùng transformation spec và label policy. |
| Chuỗi AI | Run → hợp đồng input và class_order → artifact bytes → fingerprint runtime → oracle. Pin cả provenance và order. Cùng tên/version khác weights vẫn phải bị từ chối. |
| Chính sách APP | Runtime profile, loader/version, mapping tới PredictorMetadata, AlertPolicy/version và giới hạn CSV phù hợp. Nếu cần metadata ngoài wire hiện có, xin review trước khi triển khai. Không nhận path, trust anchor hay quyền đổi profile từ request. |

- [ ] APP nhận digest manifest/container qua kênh được owner xác thực riêng. Hash trong ZIP chỉ kiểm tính nhất quán. Phân biệt SHA-256 byte gốc với JSON chuẩn hóa, LF hay fingerprint ngữ nghĩa. Ghi thuật toán cụ thể từng loại, không tự đổi newline khi chưa thống nhất.
- [ ] Chốt inventory, kích thước thực và các trần archive, entry, tổng giải nén, số file và giới hạn byte CSV/header/dòng. Kiểm số byte thực khi đọc. Từ chối link, traversal, duplicate, checksum sai, file thừa và định dạng không hỗ trợ trước khi deserialize. Không dùng 14 entry hay pin của ZIP legacy làm mặc định.
- [ ] APP, DATA và AI duyệt cách ràng buộc Prepared với state, input và transform. Đối với fixture phải so digest Prepared đã bàn giao và so từng hàng với transform từ Raw. Với dữ liệu ngoài fixture, chỉ lời khai của client không xác minh được phép biến đổi, phải chặn nếu thiếu cơ chế chứng thực đã duyệt.
- [ ] Kiểm data minimization, quyền truy cập, quy tắc giữ và xóa payload tạm, log không chứa token, đường dẫn riêng, vector input, CSV hoặc traceback nhạy cảm. Không đưa model/CSV vào Git.

## C. Ma trận kiểm thử chấp nhận đề xuất

**Tất cả ca CSV-derived dưới đây là NOT RUN.** Mã HTTP là mục tiêu theo hành vi [replay legacy](APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md) nếu được giữ lại. Chưa định nghĩa endpoint hoặc wire mới.

| ID | Setup và thao tác | Bằng chứng đạt |
|---|---|---|
| C01 | Chọn profile cũ với CSV mới và ngược lại, version thiếu/lạ, sai family, ZIP bị sửa | Chặn trước decode khi trust sai. Runtime không khả dụng trả 503, API đọc vẫn dùng được. Không fallback sang mock, không đổi hành vi 16 cột. |
| C02 | Đổi từng digest release/split/state/feature order/label mapping, dùng state fit cả dataset hoặc state không chứng minh được Train | Gate dừng trước inference. Không tạo replay được chấp nhận. Cùng version nhưng digest khác không được bỏ qua. |
| C03 | Thiếu/sai bearer, CSV vượt trần có và không Content-Length, manifest vượt giới hạn, UTF-8 lỗi | 401/413/422 theo từng trường hợp độc lập. Không gọi predictor, không ghi event. Kiểm log và quyền đọc ngoài loopback. |
| C04 | Thiếu/thừa/đảo/trùng cột, chèn label, NaN, Inf, invalid token, hàng cuối lỗi hoặc CSV rỗng | Từ chối cả input trước batch đầu. Không reorder, impute, truncate hay lưu prefix cho file không hợp lệ. |
| C05 | Cặp fixture cùng thứ tự hàng và state. Raw → DATA → Prepared và Prepared trực tiếp | Nếu baseline được duyệt, N×9 → N×71 và N×71 → N×71. Đếm một transform mỗi lô Raw mới, không transform Prepared hoặc retry đã commit. So ma trận với file AI/DATA giao theo sai số được duyệt. Không fit. |
| C06 | Sau kiểm file M2, thử prefix 1, 255, 256 và đủ 257 hàng nếu có. Thử request lô 257 | Chia 257 thành 256+1, từ chối một lô quá 256 theo API hiện tại. Kiểm riêng giới hạn hàng, byte, dòng, cột và header. Không giả định có 1024 hàng như gói cũ. |
| C07 | So từng label, xác suất, số output và class_order theo từng task ở mục A | Kiểm shape riêng, hữu hạn trong [0,1], chỉ kiểm tổng bằng 1 cho phân phối đầy đủ. So oracle theo tolerance đã chốt qua hook được AI duyệt, không thêm vector vào PredictionRecord. Sai parity chặn nghiệm thu. Output sai schema không ghi event. |
| C08 | Kiểm normal/alert theo policy fixture, confidence null, anomaly null hoặc riêng nếu có | Đúng model và label, severity do rule cung cấp, không suy từ tên lớp. Lỗi prediction hoặc alert ở hàng cuối không ghi một phần lô. |
| C09 | Gửi lại cùng key/file/manifest, đổi payload cùng key, retry song song, giữ hàng trùng | Cùng run với request tương đương, xung đột khi thay nội dung. Mỗi cặp replay_id/row_index chỉ một event, hàng trùng khác index vẫn có ID riêng. |
| C10 | Sau lô 1 thay model cùng tên/version khác weights hoặc đổi state. Retry lô cũ và lô mới | 409 BUNDLE_IDENTITY_MISMATCH trước transform/predict, giữ nguyên ID và prefix. Thay đổi lúc thoát guard phải ngăn commit. Chỉ thử khi có bundle thứ hai đã duyệt. |
| C11 | Gây lỗi SQLite giữa lô 2 trên DB test. Đóng/mở API, khôi phục runtime gốc, retry đúng range | Transaction rollback cả lô, PARTIAL giữ prefix, next_row chính xác. Không có orphan mapping. Sau COMPLETED payload được dọn. Đóng handle và tái mở cùng DB thành công. |
| C12 | GET /events, chi tiết ID, ?alert=true, /dashboard/event-summary so với SQL trên hơn một trang | Tổng, source, label, alert và timeline UTC khớp toàn DB. Kiểm phân trang, filter, count distinct ID và mapping. Không gọi event là tấn công đã xác nhận. |
| C13 | Hai tiến trình localhost, browser mở Overview, Detection History, Alert Management, đổi nguồn, mất API rồi restart | Đúng ID mẫu, model/version, UTC, provenance experimental và KPI. Empty/error rõ ràng, không fallback mock. Sau restart retry giữ nguyên ID/timestamp và số alert. Không lấy AppTest thay browser. |

## D. Quyết định và hồ sơ kết thúc

- [ ] APP/Tiến Đạt ghi SHA sạch trước và sau, phiên bản Python và dependencies, profile, digest, lệnh và exit code, suite được loại cùng lý do, log đã lọc, số hàng mỗi mode, sai số lớn nhất, đối chiếu SQL, cổng, shutdown và bằng chứng browser. Ghi riêng kết quả test trong tiến trình và demo hai tiến trình.
- [ ] DATA xác nhận feature contracts và nguồn state theo từng gói. Riêng dữ liệu thật cần xác nhận thêm sequence, split và state đúng Train. AI ký xác nhận export, class order, oracle và tolerance. APP xác nhận loader boundary, API, retry, SQLite, Dashboard. Ghi owner xử lý từng lỗi và SHA cần kiểm lại.
- [ ] Nếu chưa đủ, giữ profile tắt và thực hiện rollback theo kế hoạch. PASS kỹ thuật không cấp phép huấn luyện, không chọn model chính thức, không thay thế kiểm định khoa học và không tự mở G2/G3/G4/G5.
