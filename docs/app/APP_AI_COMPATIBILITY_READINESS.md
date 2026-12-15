# APP-AI-COMPAT-01 — Kiểm tra tương thích replay

Baseline `ab440699aa5bb05298a72f11954d1de39eaa2c67` cộng hai file chưa commit, 15/12/2026. Chỉ dùng XGBoost SYNTHETIC / EXPERIMENTAL. Official inference DISABLED, G2/G3/G4 BLOCKED, G5 NOT APPROVED.

## Chạy harness

[Harness](../../tests/api/check_ai_compatibility.py) là target pytest tường minh như [kiểm tra runtime AI](../../tests/models/check_xgboost_runtime.py). Lệnh pytest mặc định không thu thập file này. CI nhận artifact cần gọi riêng và kiểm exit code. Dùng Python 3.11.9 trong venv XGBoost, chạy từ gốc repo. Không sinh fixture, không gọi fit. Không truyền pickle, đường dẫn từ HTTP hoặc gói chưa duyệt.

Đặt `WIFI_AI_PREFITTED_FIXTURES` trỏ vào thư mục cha của `xgboost`. Thư mục con chứa manifest.json, mapping.json, state.json, file model có tên trong manifest và file ca kiểm tra. Dùng snapshot cục bộ chỉ đọc đã xác minh nguồn. Nhận hai SHA-256 chữ thường qua kênh độc lập, không tự chấp nhận hash do gói khai. Hash không xác thực nhà phát hành.

```powershell
$py = (Resolve-Path .\.venv-xgb\Scripts\python.exe).Path
$env:WIFI_AI_PREFITTED_FIXTURES = Read-Host 'Trusted fixture parent directory'
$env:APP_COMPAT_MANIFEST_SHA256 = Read-Host 'Approved raw manifest SHA-256'
$env:APP_COMPAT_CASE = 'reference'
$env:APP_COMPAT_CASE_SHA256 = Read-Host 'Approved raw reference.json SHA-256'
& $py -m pytest tests/api/check_ai_compatibility.py -q --tb=short
if ($LASTEXITCODE) { throw 'Compatibility not established' }
```

Với smoke test cục bộ, chọn `probe` và cung cấp digest của probe.json thay cho reference.json. Chế độ mặc định reference yêu cầu vector độc lập. Thiếu file, biến môi trường hoặc sai digest làm lượt kiểm tra không đạt. Không tự chuyển sang probe.

## Phạm vi kiểm chứng

- Tái sử dụng [helper HTTP và lifespan](../../tests/api/test_replay_runtime.py). [ReplayRuntimeConfig](../../src/api/replay_runtime.py) gọi loader AI, kiểm identity đầy đủ với manifest và bản lưu SQLite. TestClient dùng bearer test và DB tạm riêng cho mỗi mode. Không có mạng ngoài.
- Tạo đầu vào Prepared trước khi đếm transform, dùng cùng state đã xác minh. Chia tối đa 256 hàng/lô. Đếm DATA transform trên đường replay và thu vector từ phương thức công khai XGBoost.predict_proba thực sự được gọi trong prediction. Không thay kết quả, không thêm field API. Raw một lần/lô, Prepared và retry không chạy lại transform hoặc prediction.
- So nhãn từng dòng theo oracle và argmax theo class_order tường minh. So toàn vector, kiểm shape, miền hữu hạn và tổng hàng. Theo [AI handoff](../ai/AI_APP12_RUNTIME_HANDOFF.md) dùng atol 1e-6, rtol 0. Không suy thứ tự từ mã label. [PredictorAdapter](../../src/api/predictor_integration.py) từ chối confidence khác null khi không khai báo calibration. Fixture này không calibration, event cần confidence null. Không gán xác suất lớn nhất vào confidence.
- [APP-E2E-01](../../tests/app/test_replay_dashboard_e2e.py) đã bao phủ rollback do SQLite và hiển thị UI. Harness kiểm trường hợp khác: sửa pin ở DB tạm sau hàng đầu, kiểm 409 BUNDLE_IDENTITY_MISMATCH cho retry và hàng kế tiếp, không transform/predict, prefix và row mapping còn nguyên. Phục hồi pin chỉ trong test rồi kiểm retry và hoàn tất. Không dùng thao tác sửa DB để khôi phục production.

## Checklist bàn giao AI

- [ ] Owner, nguồn phát hành, revision, runtime/dependency versions, scope synthetic, phê duyệt độc lập cho manifest và oracle. Ghi rõ baseline nguồn nếu kiểm cross-version.
- [ ] Manifest đúng [loader](../../src/models/model_artifact.py), model_family và model_name xgboost, model_version, training_source synthetic, training_evidence null, execution_mode và fit_scope EXPERIMENTAL. SHA-256 byte gốc artifact_file_sha256 và fingerprint model đã nạp model_artifact_sha256 là hai giá trị riêng.
- [ ] Mapping 1.0, schema 1.0, feature_order feature_00 đến feature_15, float64, class_order 14 nhãn đúng thứ tự vector. State đã fit format 2, preprocessing_version "2". Gửi feature_mapping_sha256 và preprocessing_state_sha256 theo quy ước CRLF sang LF của [fixture AI](../../tests/models/fixtures/app12_model_artifact.py). Không tự fit.
- [ ] reference.json theo fixture AI, fixture_kind PREFITTED_SYNTHETIC, baseline_versions, artifact_file_sha256, model_artifact_sha256, preprocessing_sha256, preprocessing_metadata, feature_order và class_order. raw_input N×16 với ít nhất hai hàng, expected_predictions gồm predicted_label, model_name và model_version, expected_probabilities N×14 từ trước export. Gửi cả các hàng trùng, nhiều nhãn và biên batch. Xác minh baseline_versions riêng theo hướng dẫn AI nếu tuyên bố cross-version.
- [ ] Nếu Prepared được AI cung cấp riêng, yêu cầu thêm checksum, hàng tương ứng và metadata nguồn transform. Hiện Prepared được tạo cục bộ. Calibration hoặc model family khác cần review riêng.

## Bằng chứng thực chạy

Windows, Python 3.11.9, XGBoost 3.1.3, NumPy 2.4.6. Dùng bản sao tạm của fixture synthetic từ test_runtime_parity_and_retry_0 ở pytest-96, đối chiếu byte digest với pytest-95. Đây là kiểm tra cục bộ, chưa có xác thực publisher AI. Manifest SHA-256 `2ff6e193b2ee959a00c954fc43cd81fe9ff6949afaff8b3897ca6a56475577f7`, probe SHA-256 `d2709501dc1c5006cedf32461c92c6ba2f67b0b6aa1447d62cbed190e66936a7`. Không phụ thuộc đường dẫn cache trong code.

| Ca | Kết quả |
|---|---|
| Probe 3 hàng, 14 lớp, Raw và Prepared | PASS cho nhãn, so vector giữa hai đường, provenance, pin, confidence null và retry |
| Đảo hai cột không đổi argmax | PASS, bộ so sánh phát hiện sai khác |
| Artifact bị thêm byte trên bản sao | PASS, cùng request hợp lệ trả 201 ở control và 503 ở runtime lỗi, không có event |
| Schema hoặc digest khai sai, pin thay đổi sau commit | PASS, 422 lúc tạo và 409 khi chạy, giữ prefix |
| Vector độc lập từ AI, handoff mới, cross-version | NOT VERIFIED, chờ reference.json và snapshot đã duyệt |

Target probe qua pytest.main với `-q --tb=short --disable-warnings` đạt 4 passed, 2 warnings. Ca artifact ban đầu gửi body rỗng nên nhận 422, đã chuyển sang phát lại request hợp lệ. Regression dưới đây đạt 100 passed, 2 warnings (FastAPI/OpenTelemetry, Starlette/httpx). pip check đạt. Không chạy toàn suite vì fixture hiện có gọi fit. Không suy ra độ chính xác model hay tính độc lập của vector từ hai đường dùng chung bundle.

```powershell
& $py -m pytest tests/api/test_experimental_replay.py tests/api/test_predictor_integration.py tests/api/test_data_predictor_bridge.py tests/app/test_persisted_dashboard.py -q --tb=short
& $py -m pip check
```
