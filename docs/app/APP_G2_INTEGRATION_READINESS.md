# APP-G2-01 — Sẵn sàng tiếp nhận artifact DATA và AI

Ngày 2026-12-14 · Branch `feature/app-g2-integration-prep` · Baseline `develop` sau PR #24, `ebf1ed115694e6ba7b73fb807a8f72747239b262`.

**Quyết định hiện tại — chỉ duy trì XGBoost EXPERIMENTAL. G2, G3 và G4 đều BLOCKED.** APP có thể kiểm tra hồ sơ bàn giao ngoại tuyến. Chưa cho phép đưa artifact chính thức vào dịch vụ. Các checklist và ca kiểm thử đề xuất dưới đây không thay đổi API, loader hoặc SQLite.

## 1. Bằng chứng và giới hạn

| Nguồn | Đã xác nhận | Chưa được nghiệm thu |
|---|---|---|
| [DATA QA-01](../data/QA01_DATA_QUALITY_ASSURANCE.md) | DATA báo cáo 39 PKL Zenodo v1, 13 file mỗi view 50/100/200. Ba lượt DATA-12 kỹ thuật ghi 12.811.450 lượt xuất hiện của hàng, không có hàng bị từ chối. Có overlap và chuỗi trùng khác nhãn giữa các view. | Chưa xác minh header và lineage của nguồn CSV AWID3 được báo cáo gồm 58 file. G1 còn vướng ngữ nghĩa feature. Không coi các view độc lập hay cộng số hàng thành số mẫu độc lập. |
| [DATA-06](../data/DATA_SPLIT_REPORT.md), [manifest](../../data/processed/awid3_feature_fusion/split_manifest.json), [leakage report](../../data/processed/awid3_feature_fusion/split_leakage_report.json) | Đọc trực tiếp tại baseline. Cả hai báo cáo JSON ghi BLOCKED. grouping_field là null, Train/Validation/Test đều rỗng. 70/15/15 và seed 42 chỉ là cấu hình. 7 kiểm tra leakage theo partition và 2 kiểm tra provenance (required_provenance, unknown_lineage) đều BLOCKED. | Không có bằng chứng reconstruction hoàn tất, khóa capture/session/source sequence đã xác minh, split độc lập hoặc state chính thức. |
| [APP-12.2](APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md), [AI handoff](../ai/AI_APP12_RUNTIME_HANDOFF.md) | Bằng chứng lịch sử trước merge trên Python 3.11.9 gồm 681 pytest pass, 3 skip và 6/6 AI isolated với fixture synthetic đã fit. Có kiểm tra parity, đổi model, retry, rollback và cleanup Windows. | Audit này đọc source và artifact, không chạy lại suite, không tái xử lý PKL. Parity synthetic không chứng minh chất lượng mô hình, nguồn dữ liệu hay G2. |

## 2. Interface đang chạy

1. **Startup** — [main.py](../../src/api/main.py) và [ReplayRuntimeConfig](../../src/api/replay_runtime.py) nhận bốn Path cùng AlertPolicy từ server. Lifespan gọi `load_verified_replay_bundle` một lần. Cần bearer token hợp lệ. Cấu hình runtime lỗi làm replay không khả dụng, không đổi predictor APP-11. Artifact và trusted manifest thay đổi trên đĩa cần restart để nạp lại.
2. **CSV** — [replay_routes.py](../../src/api/replay_routes.py) nhận `POST /experimental/replays`, body text/csv, `X-Replay-Manifest` và `Idempotency-Key` gồm 32 ký tự hex thường. [CsvLimits](../../src/app/csv_replay.py) giới hạn 1 MiB, 10.000 hàng dữ liệu, 16 KiB mỗi dòng. Manifest tối đa 8 KiB. Replay yêu cầu đúng 16 cột float64 theo thứ tự feature_00 đến feature_15, schema và mapping 1.0. Không nhận axis_16, nhãn hoặc provenance trong ma trận. Kiểm toàn file trước khi tạo run. Giữ thứ tự và hàng trùng.
3. **Tạo replay** — So khai báo client với `identity.app_provenance()`. Server lưu toàn bộ `asdict(VerifiedBundleIdentity)` trong `replay_runs.provenance_json.bundle_identity`, gồm execution_mode. SQLite giữ payload và SHA-256 byte CSV. Khai báo nguồn, training_source_declared và caller_attestation không chứng minh lineage. Không nhận đường dẫn trusted từ HTTP.
4. **Thực thi** — `POST /experimental/replays/{replay_id}/batches` nhận start_row và row_count 1–256. Phục hồi pin trước cả retry đã commit. [VerifiedReplayBundle](../../src/models/verified_replay_bundle.py) kiểm lại fingerprint model đang nạp, mapping và state. Một execution đồng bộ giữ `verified_batch(expected)` qua chuẩn bị input, predict và tạo event, không chuyển thread trong context.
   - Raw là hàng số đầu vào của schema Feature Fusion. APP tạo ma trận NumPy float64, gọi `bundle.transform_raw` đúng một lần. Đây không phải parser PCAP hoặc bộ chuyển đổi CSV nguồn AWID3 chưa xác minh.
   - Prepared đi qua `TransformResult` với metadata lấy từ bundle sau khi so khai báo và thứ tự. Không transform lại. Việc gắn metadata không chứng minh các giá trị từng được tạo bởi state đó.
   - Cả hai đi qua FeatureBatch → PredictorAdapter → cùng bundle.predict → AlertPolicy → DetectionEvent. Không fit, không suy diễn confidence hoặc severity từ nhãn.
5. **Lưu** — Sau khi guard thoát thành công, [ReplayRepository.commit_batch](../../src/database/replay_repository.py) dùng BEGIN IMMEDIATE cho detection_events, replay_event_rows và tiến độ trong một transaction. Event ID có dạng `replay/{replay_id}/{row_index}`. Atomicity theo batch. COMPLETED xóa BLOB, giữ hash và mapping. `GET /experimental/replays/{replay_id}` trả tiến độ và provenance công khai. Retry phải khớp biên batch cũ. Giữ prefix đã commit khi batch sau lỗi.

### Khoảng cách với DATA chính thức

[InferenceTransformer](../../src/data/inference_transform.py) là API DATA riêng. Nó kiểm expected_schema, model_feature_names và tùy chọn expected_state_sha256. Mode official yêu cầu TRAIN_ONLY, technical còn nhận EXPERIMENTAL. Cả hai từ chối LEGACY_UNRECORDED. APP hiện đi qua bundle, không gọi transformer này nối tiếp. DATA-12 xuất JSONL theo view, trong khi APP nhận CSV. Chưa nghiệm thu chuyển đổi định dạng hoặc liên kết mỗi hàng với nguồn.

[TrustedModelManifest](../../src/models/model_artifact.py) hiện yêu cầu training_source=synthetic, training_evidence=null, fit_scope và execution_mode đều EXPERIMENTAL. ReplayManifest cũng giới hạn scope. **G2 đạt vẫn chưa đủ để nạp TRAIN_ONLY.** Không đổi nhãn scope, chèn field vào manifest hiện tại hoặc đổi profile để vượt giới hạn. Cần review riêng về contract và loader trước khi tiếp nhận runtime mới.

## 3. Đối chiếu checksum

Đã đo trên checkout Windows tại baseline. Hai file trong [thư mục DATA](../../data/processed/awid3_feature_fusion/) chỉ dùng làm mốc kỹ thuật. Không dùng các hash này làm pin của release tái dựng hoặc của fixture AI.

| File | SHA-256 byte gốc tại checkout | SHA-256 sau CRLF → LF |
|---|---|---|
| feature_mapping.json | `8292c27bbc692efbf7f8d246855963e3f379dfb92488808ede903fb6c5aeeb7c` | `eb5f6d9095ab56f5c6a8308bd27c42b60727ad2e028238b2a63814ee0459ad6c` |
| preprocessing_state.experimental.json | `baeab4a9df66faaa84b22a7e4043d91e13395cb32a1f82c5dfec27d36a8e1e9c` | `18301043631bbb027efeec0283a73233a021a1e3246c456f9b1064a26cc80516` |

- [DataPreprocessor.load](../../src/data/preprocessing.py) so expected_sha256 với byte gốc. [AI _verified_bytes](../../src/models/experimental_predictor.py) thay CRLF bằng LF trước khi băm mapping/state. Không parse rồi serialize lại JSON. Yêu cầu bên phát hành ghi rõ từng quy ước, ưu tiên phát hành byte LF cố định. Không thử lần lượt nhiều digest để cho qua lỗi.
- [DATA splitter](../../src/data/splitter.py) tính manifest_sha256 theo nội dung chuẩn hóa loại created_at và manifest_sha256. Phân biệt với hash file, feature_mapping_fingerprint, dataset_fingerprint, fingerprint hàng Train và Git blob ID. Đối chiếu từng loại bằng đúng hàm của chủ sở hữu.
- [AI loader](../ai/AI_MODEL_ARTIFACT_LOADER.md) so artifact_file_sha256 với byte export (tối đa 128 MiB), sau decode so model_artifact_sha256 với loaded_model_sha256. Không thay thế hai giá trị cho nhau. APP dùng verifier AI. Pin không chứa toàn bộ trusted manifest hoặc chứng cứ split.

## 4. Checklist bàn giao đề xuất

Mỗi mục cần người phê duyệt, phiên bản, vị trí bằng chứng có kiểm soát và kết quả đối chiếu. Mục chưa có bằng chứng giữ trạng thái BLOCKED. Lưu hồ sơ ngoài request hiện hành.

### DATA — Hoàng Phúc, điều kiện G2

- [ ] Bàn giao release ID, inventory theo file với kích thước và SHA-256, schema và mapping gốc, tài liệu ngữ nghĩa, mapping axis_16 ↔ 14 canonical labels mã 0–13. Xác nhận lại thứ tự, dtype và schema đầu ra sau transform. Không tự đặt nhãn Normal.
- [ ] Cung cấp bằng chứng reconstruction có thể tái lập, liên kết source/capture/session/sequence với view, block, offset và partition. Giải trình overlap, duplicate và xung đột nhãn. Không suy group từ số dòng hoặc tên file.
- [ ] Bàn giao manifest split được duyệt, chiến lược và grouping field thực, thành viên ba partition, phân bố lớp và leakage report cùng dataset fingerprint và manifest digest. Kiểm block identity, exact rows, exact sequences, overlapping sequences, group integrity, conflicting labels và cross configuration. Không random split, tự xóa duplicate hay sửa nhãn tại APP.
- [ ] State fit duy nhất trên Train có format/version, fit_scope, training_sample_count, training_dataset_fingerprint, phương pháp tính, cấu hình và checksum. Tái đối chiếu với hàng Train theo thứ tự, loại Validation/Test khỏi fit. State hiện có chỉ fit EXPERIMENTAL 50 hàng.
- [ ] Cặp raw/prepared đã duyệt có row IDs và hash ngoài ma trận, thứ tự, output chuẩn và chính sách sai số. Chốt quy trình xuất CSV từ nguồn DATA hoặc từ chối định dạng chưa hỗ trợ.

### AI — Quốc Đạt, điều kiện G3

- [ ] Bàn giao XGBoost export, manifest do bên độc lập phê duyệt, tên/version, family, file digest, loaded digest, feature_order, feature_dtype, class_order, schema/version, mapping và state digest, fit scope và execution mode. So mapping theo code và thứ tự output thực tế, không mặc định class index bằng label code.
- [ ] Liên kết chứng cứ huấn luyện với đúng release, split và state Train. Cung cấp dependency pins, hướng dẫn tái lập, bộ parity đã fit độc lập và phê duyệt đánh giá. Làm rõ calibration, nullable scores và AlertPolicy tương ứng. Không dùng parity thay cho đánh giá chính thức.

### APP — Tiến Đạt, điều kiện tiếp nhận và G4

- [ ] Kiểm kho chỉ đọc, tách quyền phát hành manifest khỏi người ghi artifact. Nếu cùng kênh phân phối, xác minh chữ ký bằng khóa ghim độc lập trước loader. Xác minh đúng snapshot sẽ dùng. Không đưa artifact riêng tư hoặc token vào Git.
- [ ] Đối chiếu tất cả liên kết release → split → Train state → model → policy. Chốt với DATA/AI cách lưu bằng chứng theo run và chứng minh prepared input. Trước khi chốt, chặn prepared cho mục đích chính thức.
- [ ] Có phê duyệt G2 và G3 cùng review riêng cho đường chạy chính thức trước E2E. Xác minh truy vết event về hàng, retry, dashboard và cảnh báo. Giữ APP-11 và chế độ demo độc lập. Chỉ trình G4 sau bằng chứng E2E được duyệt.

## 5. Quy tắc từ chối và ma trận regression

**Hiện hành** là hành vi cần giữ. **Đề xuất** là tiêu chí cho lần tích hợp sau, chưa được coi là test đã chạy. Hồ sơ thiếu, không khớp hoặc chưa được duyệt phải dừng trước khi bật runtime chính thức. Không fallback sang synthetic, tự fit lại hay ghi đè pin.

| ID | Phạm vi và ca kiểm tra | Kết quả yêu cầu | Chủ trì |
|---|---|---|---|
| R01 | Hiện hành · thiếu path, sai artifact/manifest, sai profile, policy lệch | Replay không khả dụng (503 khi đã xác thực), APP-11 độc lập. Token cấu hình sai bị từ chối khi tạo app. | APP |
| R02 | Hiện hành · CSV rỗng, sai thứ tự, axis_16, NaN/Inf, vượt byte, khai báo checksum sai | 422 với dữ liệu sai, 413 khi vượt giới hạn body. Không tạo run, không predict. | APP |
| R03 | Hiện hành · raw/prepared 1 và 256 hàng, yêu cầu 257, chia 256+1 | Transform 1/0 lần, 257 trong một batch bị từ chối. Chia hợp lệ giữ thứ tự, duplicate và parity. | APP + AI |
| R04 | Hiện hành · thay weights cùng tên/version, đổi mapping/state, thiếu pin, retry cả batch đã commit | 409 BUNDLE_IDENTITY_MISMATCH nếu pin không khớp. Không transform/predict khi phát hiện trước batch. Lỗi lúc thoát guard hủy kết quả. Giữ nguyên prefix. | APP + AI |
| R05 | Hiện hành · thay runtime giữa transform và predict, khôi phục bundle gốc | Batch đang xử lý giữ cùng bundle. Batch sau kiểm lại pin. Retry đúng biên không sinh thêm event. | APP |
| R06 | Hiện hành · lỗi SQLite giữa batch, retry sau PARTIAL, tắt TestClient | Rollback cả batch, giữ prefix. FAILED cần reset policy. Không trùng event, xóa được DB tạm trên Windows. | APP |
| R07 | Đề xuất · thiếu lineage, partition rỗng, leakage chưa chạy hoặc khác fingerprint | Chặn G2, ghi nhận phép kiểm thiếu và trả hồ sơ cho DATA. | DATA |
| R08 | Đề xuất · state ghi TRAIN_ONLY nhưng số hàng/hash lệch, có hàng Test, sai quy ước LF | Từ chối dù metadata hợp lệ về cú pháp. Kiểm cả byte giao nhận và digest đúng từng consumer. | DATA + APP |
| R09 | Đề xuất · DATA transformer và AI trên cặp raw/prepared, sai class order, mất liên kết nguồn | So output từng hàng theo tolerance đã duyệt, label và thứ tự chính xác. Không transform hai lần. Không chứng minh được thì dừng. | DATA + AI |
| R10 | Đề xuất · bundle không liên kết split, publisher chưa xác minh, thiếu parity hoặc approval | Chặn G3 và tích hợp chính thức. Loader hiện tại vẫn phải từ chối artifact ngoài phạm vi synthetic. | AI + APP |
| R11 | Đề xuất sau G2/G3 · replay → SQLite → history/alerts/summary, restart và retry | Truy vết đúng release/run/row, số event và alert khớp, không trộn nguồn khi diễn giải. G4 cần review riêng. | APP + DATA + AI |

Điểm chạy lại cho baseline kỹ thuật với Python 3.11.9 và profile xgboost. Suite AI cần WIFI_AI_PREFITTED_FIXTURES trỏ tới baseline bên ngoài theo handoff.

```powershell
python -m pytest tests/api/test_replay_runtime.py tests/api/test_experimental_replay.py tests/api/test_replay_repository.py -q
python -B -m unittest discover -s tests/models -p check_xgboost_runtime.py -v
python -m pytest tests -q
```

**Thứ tự tiếp theo** — DATA xác nhận lineage và split trước. APP đối chiếu hồ sơ và checksum ngoại tuyến. AI ràng buộc bundle với state đã nghiệm thu. Ba bên review thay đổi cần thiết theo [ma trận dự án](../PARALLEL_WORK_MATRIX.md) trước khi triển khai. Cho đến lúc đó, giữ nguyên XGBoost EXPERIMENTAL và các gate bị chặn.
