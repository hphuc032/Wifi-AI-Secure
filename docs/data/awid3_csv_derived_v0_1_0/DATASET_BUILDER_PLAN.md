# Kế hoạch Dataset Builder Wave 2 · DRAFT

AWID3-CSV-DERIVED-v0.1.0 · Phúc quyết định DATA, Quốc Đạt thực hiện sau review. Đây là thiết kế. Chưa tạo package Python, split hoặc state.

## Phạm vi và phụ thuộc

Project Plan gốc mục kiến trúc và mục 4 ưu tiên AWID3 CSV, group/time split nếu có metadata và xác minh schema thực tế. 29 feature và 14 lớp là thông tin tham khảo. 14 lớp đề xuất ở đây căn cứ đếm nhãn chính xác. Cần nhóm và giảng viên xác nhận việc dùng frame-level CSV riêng, thay đổi tiêu chí phụ thuộc lineage của kế hoạch trước, tiêu chí báo cáo nếu chỉ có đánh giá trong chuỗi và phạm vi loại lớp nếu thiếu nhóm. Giữ nguyên [hợp đồng chung](../../INTERFACE_CONTRACT.md), [kế hoạch](../../WORK_PLAN.md) và [ma trận](../../PARALLEL_WORK_MATRIX.md). Không tái sử dụng state, ID lớp hoặc artifact của dataset khác.

Base c715d8de4badd70f85ddab9dc71971b0bea262fa chứa pin G2-01 và các module DATA cần tham chiếu. Các tệp lịch sử đi cùng base giữ nguyên. Không phụ thuộc code thử nghiệm reconstruction. Quyết định nội bộ của Phúc không tự chứng nhận publisher. G2-01 INTERNAL ACCEPTED, legacy G2-02 BLOCKED, luồng mới chưa đạt G2. G2/G3/G4 BLOCKED, G5 NOT READY, official inference DISABLED.

## Module đề xuất

Tất cả đường dẫn tương đối với src/data/awid3_csv_derived/. Không thêm trường wire trước khi nhóm duyệt.

| Module và API dự kiến | Trách nhiệm | Điều kiện nghiệm thu |
|---|---|---|
| source.py · verify_snapshot(root, manifest, policy) → VerifiedSource | Tái sử dụng check_summary, check_header của src/data/g2_internal.py, kiểm bytes thật và ledger riêng | Dừng khi digest, path, symlink, header hoặc file set sai. Metadata pin không tự lọc bản ghi. |
| reader.py · iter_records(source, batch_size=1024) → iterator | CSV strict, boundary và ordinal theo TRANSFORMATION_SPEC_V1. Dùng stream read-only có giới hạn | Test quote, embedded newline, BOM, CRLF, dòng trắng, lỗi UTF-8, max bytes, header lặp và chunk cuối |
| ledger.py · classify(record, index) → disposition | SQLite index khóa duy nhất theo snapshot/path/SHA/ordinal. Kiểm cả offset, length, record digest và action | 49.396 thành viên áp dụng đúng một lần. Sai một byte, thiếu ID hoặc mâu thuẫn raw label chặn phát hành |
| lineage.py · build_index(records) → LineageIndex | Ghi ID và evidence vào kho cục bộ kiểm soát truy cập. Lập chỉ mục hash ngoài RAM | Không mất/nhân đôi ordinal khi đổi batch size. Không ghi payload hay bí mật dạng rõ |
| groups.py · audit_groups(index, evidence) → Audit và check_split(manifest, audit) | Kiểm nhóm, coverage và 7+2 theo SPLIT_STRATEGY_PROPOSAL | Từ chối thiếu bằng chứng, leakage, sai seed/digest hoặc component giao nhau |
| transform.py · fit_train(train_view, config) → FrozenState và transform(batch, state) → PreparedBatch | Tuân thủ TRANSFORMATION_SPEC_V1. Nhánh IF chỉ nhận Normal TRAIN | Reject fit ngoài TRAIN. Test sai order, token, miền, constant, unseen pair, drift, NaN/Inf, double transform |
| release.py · build_dataset(config) → DatasetManifest | Xác minh phê duyệt, tích hợp split, ghi shard và manifest. Adapter đọc X/y theo batch | Test rollback lỗi I/O, hết disk, state sai, kiểm SHA khi load và reproduce hai lượt |

## Định danh và đối soát

record_id = SHA-256 của canonical JSON array [snapshot_id, relative_path_POSIX, csv_sha256, ordinal_1based]. Lưu byte_offset, byte_length, record_sha256 riêng. Ghi reason chính theo thứ tự ledger → unknown label → feature invalid → lineage hold → eligible. Chỉ một disposition cuối mỗi ID, cờ phụ được lưu riêng. Kiểm tổng 36.962.899 = 49.396 + 36.913.503 trước khi xét điều kiện khác. Tổng candidate = unknown + feature_invalid + lineage_hold + eligible. Khi chưa có split đã duyệt, eligible chưa được cấp vào TRAIN. Dừng khi khác manifest. Không suy rằng số lần lặp vector tương đương duplicate packet.

Đầu ra nội bộ theo thư mục release/version/build_digest/ gồm source index, reason counts, lineage evidence, group và split manifests đã duyệt, ordered feature/class metadata, state, shards X/y và ID sidecar, audit, environment lock và SHA256SUMS.txt. Manifest chứa hash parent và code, version, config, seeds, digest nguồn và từng shard, số hàng, dtype, class order, exclusions, fit population. Hash byte thật, không tự hash checksum file, giữ thời điểm và path tuyệt đối ngoài nội dung deterministic. Staging trên cùng volume, kiểm tất cả trước atomic rename, không overwrite. Khi lỗi bỏ publish, giữ log đã lọc, resume chỉ khi input hashes và checkpoint trùng.

Đọc tuần tự, mặc định tối đa 1.024 hàng hoặc 32 MiB raw mỗi batch, áp dụng ngưỡng nào đến trước. Index nhóm và trùng ghi disk. Mục tiêu RSS dưới 2 GiB cần đo, không hứa giới hạn từ batch size. Nếu mọi candidate qua được, X float64 71 cột khoảng 19,53 GiB, y int64 khoảng 0,28 GiB, chưa gồm ID, SQLite, state, staging và bản sao. Kiểm disk trống trước chạy, ước lượng trên pilot và dự phòng ít nhất hai lần kích thước đầu ra cộng index và 20% biên. Không giữ hai bản CSV giải nén.

## Tích hợp AI và APP sau duyệt

- Đối chiếu src/models/random_forest.py, xgboost_classifier.py và feedforward.py. Khởi tạo theo feature_names và class_order, kiểm shape và probability order bằng fixture synthetic. RF/XGBoost nhận ma trận số. FFN chuyển float32 trong adapter có kiểm finite, kích thước đầu vào N và logits K từ metadata. Với 71 cột và 14 lớp, kiểm riêng schema mới và serialization. Không bật RF hoặc FFN runtime. Full RF trên toàn bộ hàng có thể không vừa RAM.
- Isolation Forest tham chiếu src/models/isolation_forest.py ở AI candidate 493d45d, chưa có trong base này. Phải review dependency riêng. Fit và chọn ngưỡng theo split proposal. Không coi detector là classifier 14 lớp.
- src/models/feature_fusion_input.py:12,60,77 ràng buộc input cũ 16 cột. src/models/experimental_predictor.py:60,108 kiểm FEATURE_NAMES. src/api/data_predictor_bridge.py:22,60–118 và src/api/replay_routes.py:24,60 cũng ràng buộc schema. Cần adapter và version đã review riêng cho Raw 9 và Prepared 71, fail closed nếu trộn version. Không pad/truncate, không áp dụng loader XGBoost synthetic cho dataset mới. Giữ server pin artifact, state, mapping, class order, batch 256 và [replay contract](../../app/APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md).
- Tests dự kiến trong tests/data/awid3_csv_derived/. Thử artifact synthetic theo hai batch size khác nhau, đổi thứ tự file đầu vào rồi sort, so hash từng shard và row ID. Kiểm 255/256/257/1024 ở adapter sau này. Không sửa APP hoặc AI trong Wave 1.

## Mốc triển khai và phê duyệt

Ước lượng một người 6–9 ngày công sau duyệt, không bao gồm chờ nguồn hay thời gian chạy toàn bộ. Loader và ledger 2–3 ngày, lineage/audit 2–3, state và release tests 2–3. Mốc đầu chỉ chạy kiểm tra đọc, disposition và tái lập, chưa tạo split khi thiếu group. Phúc duyệt baseline, policy, giới hạn lỗi và protocol. Tiến Đạt xác nhận version giao tiếp trước integration.

Mốc train thật nhỏ nhất sau khi đáp ứng G2 và có phê duyệt riêng: RF baseline trên tập con TRAIN cố định bằng seed 42 và hash ID, tối đa 5.000 hàng mỗi lớp có nguồn đã duyệt, không lặp để bù lớp. Ghi riêng fingerprint tập con và state. Validation theo phân phối gốc, báo coverage, Macro F1, recall từng lớp, FPR Normal và chi phí. Dừng nếu thiếu lớp. Không chọn final model từ pilot, không mở Test. Trước G2 chỉ cho phép phương án thăm dò đã được nhóm duyệt rõ trong split proposal.
