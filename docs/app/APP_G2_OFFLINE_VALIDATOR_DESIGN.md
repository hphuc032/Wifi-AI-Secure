# APP-G2-02 — Thiết kế kiểm tra ngoại tuyến hồ sơ artifact

**DESIGN ONLY** · Baseline [develop tại ad4a982](https://github.com/hphuc032/Wifi-AI-Secure/commit/ad4a9829270c63ac52e333f3da5f5886a7994fe3) · G2/G3/G4 **BLOCKED** · Official inference **DISABLED**.

## 1. Mục đích và phạm vi

Công cụ dự kiến trả lời hai câu hỏi trước khi APP nhận bàn giao. Các file có đúng bản đã được phê duyệt không? Bằng chứng DATA, AI và APP có cùng chỉ tới một release, split, state và model không? Đầu ra duy nhất là báo cáo ngoại tuyến. Thiết kế này không cài đặt validator, không thay đổi HTTP, SQLite, loader hoặc quyết định gate.

Theo [APP-G2-01](APP_G2_INTEGRATION_READINESS.md) và [DATA-06](../data/DATA_SPLIT_REPORT.md), baseline chưa có split chính thức. [Manifest](../../data/processed/awid3_feature_fusion/split_manifest.json) có ba partition rỗng, [báo cáo leakage](../../data/processed/awid3_feature_fusion/split_leakage_report.json) ghi BLOCKED cho 7 kiểm tra leakage và 2 kiểm tra provenance. VERIFIED_COPY chỉ chứng minh bản sao theo inventory. Chuỗi nội bộ 114.000 hàng PKL Deauth chưa chứng minh ghép chính xác CSV → PKL hoặc capture/session. Không suy ra reconstruction đã hoàn tất.

Phạm vi do người vận hành chọn theo chính sách đã duyệt, cố định trước khi đọc gói. Đề xuất ba phạm vi để tránh yêu cầu mở Test sớm.

| scope | Mục đích | Kiểm tra bắt buộc |
|---|---|---|
| TECHNICAL | Fixture synthetic trong môi trường cô lập, kiểm tính toàn vẹn và đường đi kỹ thuật | T01, I01–I02, D04, M02–M03, P01–P02 với policy fixture riêng |
| CANDIDATE | Kiểm hồ sơ ứng viên đã chọn bằng Validation, trước AI-13 | Tất cả trừ E02. E01 kiểm bản đóng băng, không đọc Test |
| FINAL_EVIDENCE | Đối chiếu thêm báo cáo Test độc lập sau đóng băng | Toàn bộ, gồm E02 |

P03 và P04 bắt buộc trong mọi scope nếu policy yêu cầu nhánh anomaly hoặc đầu vào prepared tương ứng. Nếu một nhánh được khai báo trong hồ sơ thì cũng phải kiểm. Không tự hạ scope khi thiếu bằng chứng. CANDIDATE là phạm vi kiểm tra tài liệu và artifact, không định nghĩa lại G3.

**PASS ở bất kỳ phạm vi nào (TECHNICAL, CANDIDATE hoặc FINAL_EVIDENCE) chỉ xác nhận các kiểm tra bắt buộc trong phạm vi đó đã chạy và đạt.** Việc mở từng gate G2, G3, G4 và việc kích hoạt official inference đều cần quyết định phê duyệt riêng. Validator không tự cấp các quyền này.

## 2. Ranh giới tin cậy

1. APP nhận ngoại tuyến policy có version, digest, danh sách publisher và khóa hoặc digest được phê duyệt qua kênh độc lập. Policy quy định scope, loại file, giới hạn tài nguyên, loader và sai số. Không lấy trust anchor, quyền bỏ qua check, đường dẫn thực thi hoặc ngưỡng từ gói tự khai.
2. Xem manifest, file và báo cáo đi kèm là chưa tin cậy. Đọc manifest có giới hạn, kiểm publisher trước khi dùng đường dẫn bên trong. Nếu dùng chung kênh phát hành, cần chữ ký xác minh bằng khóa đã ghim theo [chính sách loader](../ai/AI_MODEL_ARTIFACT_LOADER.md). Hash đi kèm cùng file không tự xác thực publisher.
3. Chỉ nhận file thường trong thư mục bàn giao chỉ đọc. Chặn URL, đường dẫn tuyệt đối, thoát thư mục, symlink/junction và tên trùng sau chuẩn hóa trên hệ đích. Kiểm giới hạn số file, từng file, tổng byte và độ sâu JSON trước hoặc trong khi đọc. Dừng khi vượt giới hạn. Từ chối khóa JSON lặp, giá trị không hữu hạn, kiểu sai và role mơ hồ.
4. Băm theo luồng trên bản chụp riêng bất biến. Parser và loader chỉ dùng đúng byte đã kiểm. Phát hiện nguồn đổi trong lần đọc thì hủy kết quả liên quan. Không sửa artifact, chuẩn hóa tại chỗ, giải tuần tự PKL tùy ý, tải mã qua mạng, fit/refit, gọi API, ghi event hoặc đổi cấu hình runtime. Chỉ ghi báo cáo ngoài thư mục input.
5. Chỉ sau khi đạt điều kiện tin cậy và toàn vẹn mới được dùng loader đã duyệt trong tiến trình cô lập, giới hạn RAM và thời gian. Chỉ chạy parity trên vector tham chiếu được phép. Không mở dữ liệu Test trong validator. Nếu môi trường không đáp ứng, dừng bước phụ thuộc. Không dùng model synthetic thay thế.

## 3. Hồ sơ đầu vào đề xuất

Đây là danh mục logic cho bàn giao ngoại tuyến. Không thêm trường vào manifest runtime hiện tại.

| Nguồn | Hồ sơ cần nhận | Liên kết cần đối chiếu |
|---|---|---|
| APP và người duyệt độc lập | Policy, danh sách loại/version được chấp nhận, bằng chứng publisher, loader được duyệt, hợp đồng output và ngưỡng | Policy ID và digest gắn với scope, publisher, phiên bản runtime và model family |
| DATA | Release ID, inventory, schema, mapping, nguồn và tọa độ hàng/block, split manifest được duyệt, leakage report, state đã fit và bằng chứng fit | Release → dataset fingerprint → split digest → Train fingerprint và số hàng → state digest |
| AI | Báo cáo lựa chọn AI-10, cấu hình training, Git SHA đầy đủ, seed, phiên bản dependencies/runtime, manifest và export model, feature_order, class_order, hồ sơ calibration và anomaly nếu có | Model family, name/version, file digest và loaded fingerprint → cùng release, split, Train, mapping và state |
| DATA + AI | Vector parity, đầu ra chuẩn, row ID, metadata và liên kết raw/prepared nếu áp dụng | Cùng thứ tự feature, cùng state, cùng model và quy ước số học |
| AI và bên đánh giá | Biên bản đóng băng, phê duyệt ngưỡng và báo cáo AI-13 ở FINAL_EVIDENCE | Phiên bản đã khóa → bằng chứng truy cập Test độc lập → kết quả và phê duyệt |

Mỗi mục inventory có ID duy nhất, role, loại, version, đường dẫn tương đối, kích thước byte, SHA-256 gốc, chủ sở hữu và tham chiếu phê duyệt. Mỗi fingerprint bổ sung phải có tên phương pháp, phiên bản, đối tượng và giá trị. Chỉ nhận mã tham chiếu khi policy cho phép kiểm chứng bằng chứng đã ký thay cho dữ liệu nhạy cảm. Không tự coi dòng chữ PASS là bằng chứng.

## 4. Quy tắc xác minh

### 4.1 Các loại digest

| Đối tượng | Cách đối chiếu |
|---|---|
| File và manifest đầu vào | SHA-256 trên toàn bộ byte gốc, 64 ký tự hex thường trong report. Đếm byte thực. Không thay bằng Git blob ID hay JSON serialize lại. |
| Mapping và state | [DATA load](../../src/data/preprocessing.py) kiểm state theo byte gốc. [AI experimental](../../src/models/experimental_predictor.py) băm mapping/state sau thay CRLF bằng LF. Ghi digest riêng cho từng convention khi cần, không thử digest khác để cứu mismatch. |
| Split và mapping | Theo [DATA splitter](../../src/data/splitter.py), manifest_sha256 loại created_at và chính manifest_sha256 khi tính fingerprint. feature_mapping_fingerprint dựa trên mapping.to_dict(). Không dùng fingerprint của assignments thay manifest_sha256. |
| Train | Đối chiếu training_dataset_fingerprint theo fingerprint_method của DATA trên tên đã sắp đúng thứ tự và các hàng feature Train đã chuẩn hóa theo thứ tự fit. So training_sample_count. Không dùng hash toàn dataset hoặc tự fit để tái tạo. |
| Model | Theo [loader](../../src/models/model_artifact.py), artifact_file_sha256 đối chiếu byte export trước decode. Sau load, dùng API fingerprint được AI duyệt cho từng họ. [VerifiedReplayBundle](../../src/models/verified_replay_bundle.py) hiện dùng loaded_model_sha256 cho model_artifact_sha256. Không viết lại thuật toán AI hoặc đồng nhất hai digest. |

### 4.2 Điều kiện nghiệp vụ

- **DATA.** Đối chiếu khóa source/capture/session/sequence và offset bằng chứng độc lập. Không suy từ tên file, nhãn, số dòng hay chuỗi PKL. Kiểm ba partition không rỗng, đúng group, không lẫn Validation/Test vào fit. Không gộp view 50/100/200 thành ba mẫu độc lập, tự chia lại hoặc xóa duplicate. Yêu cầu cùng dataset fingerprint và manifest_sha256 ở các báo cáo.
- **State.** CANDIDATE và FINAL_EVIDENCE yêu cầu TRAIN_ONLY được chứng minh bằng tập Train đã duyệt. Đối chiếu format, schema, thứ tự, dtype, fitted metadata và digest. [InferenceTransformer](../../src/data/inference_transform.py) kiểm scope và output schema nhưng không tự chứng minh nguồn Train. TECHNICAL chỉ dùng fixture có scope đã khai báo trong policy thử nghiệm.
- **Lựa chọn model.** Theo [AI-00](../ai/AI-00_PROBLEM_DESIGN.md), AI-10 so sánh ứng viên bằng Validation theo tiêu chí đã duyệt. Chưa chọn trước họ model. [Handoff APP-12.2](../ai/AI_APP12_RUNTIME_HANDOFF.md) chỉ hỗ trợ XGBoost EXPERIMENTAL, training_source synthetic và training_evidence null. Không nạp hồ sơ chính thức bằng loader này. Giới hạn 128 MiB hiện tại của loader không phải mặc định cho mọi họ.
- **Prediction.** Dùng feature_order và dtype đã duyệt, không reorder. Với Feature Fusion v1 kiểm feature_00 đến feature_15, float64, loại axis_16 khỏi schema input và so mapping 14 nhãn mã 0–13. So class_order tường minh với cột xác suất, label và code, không coi index là code. Kiểm số hàng, shape, số hữu hạn, xác suất trong [0,1], tổng theo hàng theo tolerance đã duyệt. Mỗi phần tử phải thỏa `abs(actual - reference) <= atol + rtol * abs(reference)`. Nhãn và code phải khớp tuyệt đối. Không suy calibration từ parity.
- **Confidence và anomaly.** Confidence phải null nếu không có calibration được duyệt cho đúng phiên bản. Khi có, kiểm quy tắc và giá trị tham chiếu. Isolation Forest là nhánh riêng fit trên Normal-only Train, ngưỡng chọn bằng Validation. Đối chiếu score, threshold, hướng so sánh và xử lý bằng ngưỡng. Không dùng anomaly score như xác suất lớp. Severity do AlertPolicy đã duyệt quyết định.
- **Prepared.** Đòi bằng chứng row ID → nguồn → state → giá trị prepared. So với raw transform một lần trên vector đã duyệt, không transform lại prepared. Metadata khớp không đủ chứng minh nguồn.
- **Đánh giá.** Trước AI-13 đóng băng model, preprocessing, schema/mapping, calibration và ngưỡng. So digest bản khóa và thứ tự thời gian với hồ sơ đánh giá độc lập. E02 kiểm báo cáo Test theo đúng bản khóa và ngưỡng đã duyệt. Không dùng Test để chọn model, chọn feature hoặc điều chỉnh ngưỡng. Thiếu nhật ký độc lập thì chưa thể xác minh chỉ từ timestamp.

## 5. Mã kiểm tra và thứ tự quyết định

| ID | Đối tượng | Ví dụ BLOCKED | Ví dụ FAIL |
|---|---|---|---|
| T01 | Policy và publisher | Chưa có trust anchor, chưa xác minh publisher | Chữ ký sai hoặc publisher bị cấm theo policy |
| I01 | Inventory, loại, version, giới hạn | Artifact chưa bàn giao hoặc chưa có xác nhận độc lập rằng snapshot đã hoàn chỉnh, version chưa hỗ trợ | Snapshot được xác nhận độc lập là hoàn chỉnh nhưng thiếu artifact bắt buộc theo manifest đã xác thực. Sai loại đã khai, đường dẫn ngoài root hoặc vượt giới hạn cũng là FAIL |
| I02 | Size, raw SHA-256, fingerprint theo phương pháp | Thiếu digest hoặc phương pháp chưa duyệt | Sai size, digest hoặc snapshot thay đổi |
| D01 | Release và lineage | Capture/session chưa xác minh | Khóa nguồn mâu thuẫn |
| D02 | Split manifest đã duyệt | Chưa có split, trạng thái BLOCKED | Khai PASS nhưng partition rỗng hoặc sai digest |
| D03 | 7 leakage + 2 provenance | Thiếu check, chưa chạy hoặc BLOCKED | Leakage xác nhận, kết quả mâu thuẫn hoặc REJECTED |
| D04 | State và schema theo scope | Thiếu chứng cứ fit bắt buộc | Sai scope, Train fingerprint, số hàng hoặc feature order |
| M01 | AI-10 và provenance huấn luyện | Thiếu SHA, seed, config, versions hoặc approval | Sai họ so với quyết định AI-10 hoặc khác split/state |
| M02 | Loader được phép | Họ chưa hỗ trợ hoặc chưa có loader an toàn | Loader bị thay đổi so với bản được duyệt |
| M03 | Model đã load | Không thể kiểm fingerprint vì M02 bị chặn | Loaded fingerprint khác dù file digest khớp |
| P01 | Schema, parity, class order | Thiếu oracle hoặc tolerance | Sai shape, nhãn, code, xác suất hoặc thứ tự |
| P02 | Calibration | Thiếu policy output | Confidence khác null khi chưa duyệt calibration |
| P03 | Isolation Forest nếu áp dụng | Thiếu chứng cứ chọn threshold | Sai chiều, ngưỡng hoặc score |
| P04 | Prepared nếu áp dụng | Thiếu liên kết nguồn | Sai row ID, giá trị hoặc state |
| E01 | Bản đóng băng | Thiếu phê duyệt | Thành phần đã khóa khác hồ sơ |
| E02 | AI-13 độc lập | Thiếu báo cáo hoặc bằng chứng độc lập | Test trước freeze, dùng Test để tuning, sai bản khóa hoặc không đạt ngưỡng bắt buộc |

D03 ghi từng kết quả con theo khóa DATA. Bảy khóa leakage gồm block_identity, exact_rows, exact_sequences, overlapping_sequences, group_integrity, conflicting_labels, cross_configuration. Hai khóa provenance gồm required_provenance và unknown_lineage. Phải đạt đủ chín trên cùng split.

Với I01, xác thực manifest cho biết artifact nào bắt buộc. Để kết luận FAIL vì thiếu artifact, cần thêm bằng chứng độc lập xác nhận đã nhận trọn snapshot đang kiểm, chẳng hạn biên nhận đã xác thực từ hệ thống chuyển giao gắn với ID snapshot và digest manifest. Không dùng tuyên bố hoàn chỉnh của chính gói làm bằng chứng này.

1. Lập danh sách check bắt buộc từ policy trước khi kiểm gói. T01 → I01 → I02 trước khi phân tích sâu. Không nạp model nếu trust, inventory, DATA bắt buộc, lựa chọn model hoặc M02 chưa đạt. Không gọi predictor khi M03 chưa đạt.
2. Nếu tiền điều kiện không đạt, ghi BLOCKED kèm ID phụ thuộc cho từng check bị chặn. Không gán PASS cho check chưa chạy. Ghi riêng các check ngoài phạm vi cùng lý do. Tiếp tục các kiểm tra độc lập chỉ khi an toàn.
3. Tổng hợp **FAIL > BLOCKED > PASS**. Vi phạm đã xác nhận luôn ưu tiên, kể cả khi thiếu bằng chứng khác. Không tự chọn một trong hai chứng cứ xung đột. Trường hợp không xác minh được, lỗi I/O, timeout hoặc policy chưa duyệt phải chặn. Report thiếu, không hợp lệ hoặc thiếu check bắt buộc không được dùng để chấp thuận.
4. Chạy lại bằng snapshot mới sau khi owner khắc phục. Giữ báo cáo cũ, không sửa đầu vào hay tự hạ yêu cầu. Chưa có chính sách trust được duyệt thì mặc định BLOCKED trước load.

## 6. Cấu trúc JSON report đề xuất

Ví dụ **mô phỏng** khi không thể xác thực publisher. Đây là report bị chặn sớm, chưa tin cậy inventory. Các giá trị version và timestamp chỉ minh họa.

```json
{
  "report_schema_version": "1.0",
  "validator_version": "0.1.0-design",
  "execution_timestamp": "2026-12-14T08:00:00Z",
  "scope": "TECHNICAL",
  "policy_id": "fixture-policy-v1",
  "input_manifest_identity": {
    "id": null,
    "version": null,
    "raw_sha256": null,
    "publisher_verified": false
  },
  "artifact_inventory": [],
  "evidence_references": [],
  "owner": "APP",
  "checks": [
    {"id":"T01","owner":"APP","result":"BLOCKED","executed":true,"reason":"TRUST_ANCHOR_MISSING","evidence_refs":[]},
    {"id":"I01","owner":"APP","result":"BLOCKED","executed":false,"reason":"REQUIRES_T01","evidence_refs":[]},
    {"id":"I02","owner":"APP","result":"BLOCKED","executed":false,"reason":"REQUIRES_I01","evidence_refs":[]},
    {"id":"D04","owner":"DATA","result":"BLOCKED","executed":false,"reason":"REQUIRES_I02","evidence_refs":[]},
    {"id":"M02","owner":"AI","result":"BLOCKED","executed":false,"reason":"REQUIRES_I02","evidence_refs":[]},
    {"id":"M03","owner":"AI","result":"BLOCKED","executed":false,"reason":"REQUIRES_M02","evidence_refs":[]},
    {"id":"P01","owner":"AI","result":"BLOCKED","executed":false,"reason":"REQUIRES_M03","evidence_refs":[]},
    {"id":"P02","owner":"AI","result":"BLOCKED","executed":false,"reason":"REQUIRES_M03","evidence_refs":[]}
  ],
  "out_of_scope": [
    {"ids":["D01","D02","D03","M01","E01","E02"],"reason":"TECHNICAL_ONLY"},
    {"ids":["P03","P04"],"reason":"OPTIONAL_BRANCHES_DISABLED_BY_FIXTURE_POLICY"}
  ],
  "overall_decision": "BLOCKED",
  "blocker_reasons": ["T01:TRUST_ANCHOR_MISSING"]
}
```

Quy ước cho reader và writer dự kiến:

- Các khóa cấp cao trong ví dụ bắt buộc. Timestamp theo RFC 3339 UTC. Validator version, report schema version và policy ID được quản lý riêng. Ghi thêm policy SHA-256 khi có policy đã xác thực. ID và version manifest chỉ lấy sau xác thực. Digest raw tính trên byte đã đọc, null nếu chưa đọc được. Không dùng null để thay cho bằng chứng đạt.
- Mỗi phần tử artifact_inventory gồm id, type, version, owner, size_bytes, expected_size_bytes, raw_sha256, expected_raw_sha256, fingerprints và evidence_refs. Kích thước là số nguyên không âm. fingerprints là mảng gồm method, version, expected và observed. Dùng null cho giá trị chưa đo, có check giải thích. Digest SHA-256 phải đúng định dạng đã nêu.
- evidence_references là mảng đối tượng gồm id duy nhất, owner, loại bằng chứng, version và raw_sha256. evidence_refs chỉ tham chiếu ID tồn tại. Mỗi check đã đạt cần bằng chứng truy vết được. D03 kèm mảng subchecks có id, result và evidence_refs. Mỗi check bắt buộc xuất hiện đúng một lần.
- owner nhận APP, DATA hoặc AI theo trách nhiệm xử lý. result và overall_decision nhận PASS, FAIL hoặc BLOCKED. executed là boolean. reason là mã ổn định, có thể null khi PASS. blocker_reasons liệt kê nguyên nhân gốc FAIL/BLOCKED theo ID, rỗng khi PASS. Consumer tính lại quyết định từ checks và policy.
- Không xuất đường dẫn tuyệt đối, token, khóa, dữ liệu hàng, nội dung model hoặc exception nội bộ. Ghi report hoàn chỉnh một lần, không công bố file dở dang như kết quả hợp lệ.

## 7. Ma trận regression dự kiến

Tất cả ca dưới đây dùng fixture mô phỏng trong tương lai. Mỗi ca giả định các điều kiện khác đạt, trừ khi nêu rõ. Không dùng Test thật hoặc coi kết quả mô phỏng là nghiệm thu.

| Ca | Biến đổi fixture | Kỳ vọng |
|---|---|---|
| V01 | TECHNICAL hợp lệ, policy riêng và vector synthetic có oracle | PASS trong TECHNICAL, không mở gate |
| V02 | Cùng một export bắt buộc theo manifest đã xác thực. A) Chưa bàn giao hoặc chỉ có gói tự khai hoàn chỉnh. B) Có xác nhận độc lập snapshot đã hoàn chỉnh nhưng thiếu export. | A) I01 BLOCKED. B) I01 FAIL. Cả hai trường hợp đều không gọi loader. I02 không chạy nên ghi BLOCKED, executed=false, REQUIRES_I01. |
| V03 | Đổi một byte hoặc size. Đối chứng CRLF/LF có digest riêng | I02 FAIL khi raw sai dù LF khớp. Đạt khi cả hai đúng theo policy |
| V04 | Đảo feature hoặc hoán cột xác suất nhưng giữ nhãn dự đoán | D04 hoặc P01 FAIL, không tự reorder |
| V05 | Chỉ có VERIFIED_COPY, thiếu capture/session | D01 BLOCKED |
| V06 | Split khai PASS nhưng Test rỗng. Đối chứng manifest BLOCKED hiện có | D02 FAIL cho khai báo sai, BLOCKED cho baseline |
| V07 | TRAIN_ONLY sai fingerprint hoặc có hàng Validation trong fit | D04 FAIL, không refit |
| V08 | Export khác họ thắng AI-10 | M01 FAIL |
| V09 | Đúng họ thắng nhưng không có secure loader | M02 BLOCKED, M03 không chạy, không fallback |
| V10 | Thiếu Test độc lập | E02 BLOCKED trong FINAL_EVIDENCE, ngoài scope CANDIDATE |
| V11 | Không có trust anchor hoặc chữ ký sai | T01 BLOCKED hoặc FAIL tương ứng, không decode |
| V12 | Prepared khác nguồn/state dù header hợp lệ | P04 FAIL, không transform lại |
| V13 | Hai báo cáo được duyệt ghi khác split digest, đồng thời thiếu evidence khác | FAIL ưu tiên BLOCKED, giữ cả hai lý do |
| V14 | Thiếu 1/9 check, hoặc phát hiện overlap xuyên partition | D03 BLOCKED khi thiếu, FAIL khi xác nhận overlap |
| V15 | Cùng name/version nhưng đổi weights, file mới có digest hợp lệ | M03 FAIL khi lệch fingerprint đã ghim, không predict |
| V16 | Xác suất sát biên tolerance, sai code, confidence có giá trị khi chưa duyệt calibration | P01 kiểm cả hai phía biên và code chính xác. P02 FAIL với confidence trái phép, chấp nhận null |
| V17 | Isolation Forest có score dưới, bằng, trên threshold | P03 theo comparator đã duyệt, không chuyển score thành confidence |
| V18 | Test trước freeze, đổi ngưỡng sau Test hoặc chọn model bằng Test | E01/E02 hoặc M01 FAIL |
| V19 | Nguồn đổi khi đọc, đường dẫn vượt root, JSON trùng key hoặc vượt giới hạn | I01/I02 FAIL, không chạy mã gói, input nguyên vẹn |
| V20 | Thiếu check trong report, tham chiếu đứt hoặc overall_decision tự khai PASS sai | Reader từ chối report, không cấp phép |

## 8. Trách nhiệm

| Owner | Chuẩn bị và xác nhận | Xử lý khi bị chặn |
|---|---|---|
| DATA — Hoàng Phúc | Release, inventory, lineage, split, 7+2 check, state Train, mapping, cặp raw/prepared | Cung cấp bằng chứng nguồn và tái lập fingerprint theo đúng phương pháp |
| AI — Quốc Đạt | AI-10, training provenance, model identity, loader, class order, parity, calibration, anomaly, freeze và AI-13 | Xác minh export và bằng chứng đánh giá đúng bản đã khóa |
| APP — Tiến Đạt | Policy thực thi, kiểm trust theo phê duyệt độc lập, cô lập, tổng hợp report, kiểm contract và regression | Dừng tiếp nhận, gửi mã check và evidence ID cho owner, không tự sửa file |
| Ba bên | Phê duyệt phạm vi, người xác thực độc lập, tiêu chí và trình tự gate | Ghi quyết định riêng ngoài report của validator |

## 9. Quyết định còn mở

1. **G3 ↔ AI-11.** [Ma trận dự án](../PARALLEL_WORK_MATRIX.md) yêu cầu Predictor API tại G3 nhưng đặt AI-11 ở Wave 3.1 sau G2 + G3. Ba bên cần chọn bằng chứng interface ứng viên được review hay phê duyệt một bước xác minh đóng gói giới hạn trước G3. Thiết kế không quyết định thay nhóm.
2. **APP + chủ thể phê duyệt.** Chốt trust anchor, chữ ký, thu hồi và thời hạn policy ngoại tuyến, phân loại publisher không xác minh được, giới hạn tài nguyên, lưu giữ và xác thực report.
3. **DATA + APP.** Chốt version fingerprint, quy ước byte Windows, bằng chứng thay thế khi không được chuyển hàng Train, xử lý lineage chưa giải quyết và định dạng liên kết prepared.
4. **AI + APP.** Chốt loader sau AI-10, adapter lấy xác suất tham chiếu ngoài HTTP, tolerance, calibration, comparator anomaly và giao thức chứng minh freeze trước Test. Không mặc định model chính thức là XGBoost.

## 10. Điều kiện nghiệm thu implementation tương lai

- [ ] Ba bên duyệt danh mục artifact, policy, phân quyền, schema report và phạm vi. Mục chưa chốt có hành vi BLOCKED được kiểm thử.
- [ ] V01–V20 chạy tự động với fixture biệt lập, bao gồm kiểm không gọi loader/predictor khi tiền điều kiện lỗi và không đọc Test sớm.
- [ ] Hai lần chạy cùng snapshot và policy cho cùng ID, digest, kết quả và thứ tự lý do sau khi bỏ timestamp. Report đọc lại được, kiểm đủ check, enum, reference và precedence.
- [ ] Đo giới hạn bộ nhớ, thời gian, kích thước trên Windows và môi trường CI được duyệt. Chứng minh không ghi input, không giữ file handle, không truy cập mạng, không fit và không ghi SQLite.
- [ ] Regression APP-11/APP-12.2 và AI isolated giữ nguyên. Không thay đổi wire contract, database, XGBoost EXPERIMENTAL hoặc gate bằng kết quả validator.
- [ ] Review độc lập bằng chứng và giới hạn trước khi dùng để hỗ trợ quyết định. Việc nghiệm thu công cụ và nghiệm thu DATA/model/E2E là các quyết định riêng.
