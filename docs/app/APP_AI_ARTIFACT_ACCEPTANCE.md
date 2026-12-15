# APP-AI-COMPAT-02 — XGBoost synthetic handoff

15/12/2026 · Windows x64 · branch `feature/app-ai-compatibility-harness`.

## COMPAT-05 — MANUAL VERIFICATION GATE

[Script Windows PowerShell](../../scripts/Verify-AppAiHandoff.ps1) chạy thủ công, không phải GitHub CI. Từ gốc checkout sạch của commit cuối PR #36, dùng CPython 3.11.9 và venv XGBoost có sẵn. Đặt ZIP đã duyệt ngoài Git trong thư mục cục bộ tin cậy, không thay đổi file trong lúc chạy. Script không tải hay tạo artifact. Không truyền token.

```powershell
$zip = Join-Path $HOME 'Downloads/ai-xgboost-synthetic-app-handoff.zip'
powershell.exe -NoProfile -File .\scripts\Verify-AppAiHandoff.ps1 -Archive $zip -Python .\.venv-xgb\Scripts\python.exe
if ($LASTEXITCODE -ne 0) { throw 'Manual verification failed' }
```

Đối chiếu SHA với HEAD của PR. Giữ log `%TEMP%\app-ai-gate-<GUID>.txt` ngoài Git. Chỉ công nhận log kết thúc bằng `PASS committed HEAD=<SHA>` với đúng SHA cần duyệt. Log ghi UTC, HEAD và trạng thái trước/sau, executable, Python version, SHA-256 ZIP, lệnh pytest, kết quả và exit code. Không công khai đường dẫn tài khoản nếu chia sẻ log. Khi HEAD thay đổi, chạy lại và đưa kết quả vào bình luận PR. Không commit log.

Gate dùng cùng _snapshot với adapter. lstat từ chối symlink ở chính file ZIP và file không thường trước open. Giữ nguyên pin, giới hạn, allowlist 14 tên và rollback. Kiểm tra này không bảo vệ thư mục cha do bên khác kiểm soát hoặc thay đường dẫn đồng thời. Mỗi suite xác thực lại snapshot trước khi xử lý gói.

### Bằng chứng trước commit

Baseline sạch khi bắt đầu `732fe7f2d98a092b775c2a47e9f16be5411e055e`. Đã chạy trên working tree có thay đổi COMPAT-05 bằng Windows PowerShell 5.1, Python 3.11.9 x64. **Chưa có kết quả trên commit cuối.** Chế độ -Preview luôn đánh dấu bằng chứng thử, kể cả khi test đạt. Đã kiểm chứng chế độ mặc định từ chối working tree bẩn, preview từ chối file không tồn tại và digest sai trước pytest (exit 1 từng ca).

```powershell
$env:APP_AI_ZIP = Join-Path $HOME 'Downloads/ai-xgboost-synthetic-app-handoff.zip'
$py = '.\.venv-xgb\Scripts\python.exe'
powershell.exe -NoProfile -File .\scripts\Verify-AppAiHandoff.ps1 -Archive $env:APP_AI_ZIP -Preview
& $py -m pytest tests/api/check_ai_zip_security.py::test_archive_symlink_rejected_before_read -q -s
& $py -m pytest tests --ignore=tests/api/test_replay_runtime.py -q -rs --tb=short
& $py -m pip check
git diff --check
```

| Lượt COMPAT-05 | Kết quả | Exit |
|---|---|---:|
| check_ai_metadata.py | 19 passed, 2 warnings | 0 |
| check_ai_zip_security.py | 21 passed | 0 |
| check_ai_zip.py | 18 passed, 2 warnings, max delta 0.0 | 0 |
| Symlink chạy riêng (đã tính trong 21) | 1 passed, mô phỏng lstat vì Windows từ chối tạo symlink thật với WinError 1314 | 0 |
| Regression theo phạm vi mục 5 | 680 passed, 3 skipped DATA thiếu WIFI_ZENODO_ROOT, 2 warnings | 0 |
| pip check và git diff --check | PASS | 0 |

Ba target gate chạy riêng với `-m pytest tests/api/<tên file> -q -s --tb=short -x`. Script dừng khi exit khác 0, số ca đạt khác 19/21/18 hoặc kết quả không đầy đủ. Cập nhật số kỳ vọng khi review thay đổi test. Kết quả 20 ca security trong COMPAT-04 và mục 6 thuộc revision trước.

### Giới hạn nghiệm thu hiện tại

| Hạng mục | Trạng thái |
|---|---|
| Cross-version | NOT VERIFIED |
| AI test_reject_real_synthetic_exports_before_decode | NOT RUN |
| test_weight_swap_rollback_and_restore | NOT RUN |
| Đánh giá độc lập chất lượng khoa học của model | NOT VERIFIED |
| HTTP/UI qua trình duyệt | HISTORICAL PASS trên 4d4e847 cùng thay đổi COMPAT-02 chưa commit, trước giới hạn ZIP. Không chạy lại trong COMPAT-05. |

Official inference DISABLED. G2/G3/G4 BLOCKED. G5 NOT APPROVED.

## Bằng chứng lịch sử COMPAT-01 đến COMPAT-04

| Phạm vi | Quyết định | Căn cứ |
|---|---|---|
| STATIC VERIFIED | PASS | SHA-256 ngoài gói, CRC, 13/13 checksum, metadata, dữ liệu và identity |
| HTTP VERIFIED | HISTORICAL PASS | Hai upload 1.024 hàng, bearer, batch, retry, restart qua loopback |
| UI VERIFIED | HISTORICAL PASS | Chrome thật, Overview, Detection History và Alert Management, xem chi tiết trước và sau restart |
| INDEPENDENT ARTIFACT ACCEPTANCE (EXPERIMENTAL) | PASS giới hạn | APP chạy độc lập trên đúng ZIP SYNTHETIC / EXPERIMENTAL và so với oracle do AI bàn giao |

Chấp nhận kỹ thuật chỉ áp dụng cho đúng digest dưới đây. APP không xác minh độc lập quá trình huấn luyện hoặc tạo oracle. Không dùng làm đánh giá chất lượng, lựa chọn model hoặc chứng nhận publisher. Official inference DISABLED. G2/G3/G4 BLOCKED. G5 NOT APPROVED.

### Nguồn bằng chứng

| Tệp | Phạm vi |
|---|---|
| `probe.json` | Smoke test 3 hàng. Probe đã dùng có nhãn kỳ vọng, không có vector xác suất độc lập. Đối chiếu Raw/Prepared với nhau chỉ kiểm tra tính nhất quán. |
| `reference.json` | Contract prefitted synthetic cũ, có `baseline_versions`, `expected_predictions` và `expected_probabilities`. Test schema dùng dữ liệu mẫu, chưa chạy baseline cross-version đầy đủ. |
| `references.json` | AI cung cấp 1.024 nhãn và ma trận 1.024 × 14 trong ZIP. APP chạy lại cả hai đường, đối chiếu từng hàng theo `class_order`. Không sinh lại oracle. |

APP xác minh độc lập việc tích hợp và khả năng tái hiện đầu ra AI. Nhãn dự đoán của AI không phải ground truth để đánh giá khoa học chất lượng model.

### Lịch sử thực thi

| Mốc Git | Nguồn thực thi thực tế |
|---|---|
| `4d4e8476fe2f4fc2969598e0d6f25c15cce14f71` — COMPAT-01, baseline của COMPAT-02 | Probe 4 và regression 100 chạy trước commit trên `ab440699aa5bb05298a72f11954d1de39eaa2c67` kèm thay đổi COMPAT-01. |
| `70d67dcaff506dc383950d71e1abc6b18bd354d0` — COMPAT-02, ZIP | Kiểm tra ZIP, parity và regression trước commit dùng `4d4e847` kèm thay đổi COMPAT-02. Cả hai lượt HTTP/Chrome thật dùng working tree này trước khi bổ sung giới hạn ZIP. Không lưu SHA riêng cho snapshot chưa commit. |
| `9a8ef79ec09a6fa8fe07c3f16509892962484b01` — COMPAT-03, metadata và adapter | Lượt P3 trước commit dùng `70d67dc` kèm thay đổi COMPAT-03. Lượt COMPAT-04 chạy lại trên **commit sạch 9a8ef79** trước khi sửa tài liệu. Không chạy lại browser, không tạo ảnh mới. |

### COMPAT-04 — kiểm tra trên commit sạch

Windows x64, `.venv-xgb`, CPython 3.11.9, pip 24.0, pytest 9.2.0, XGBoost 3.1.3, NumPy 2.4.6, scikit-learn 1.7.2, FastAPI 0.165.0, Uvicorn 0.54.0, Streamlit 1.67.0. Cần ZIP đã duyệt ở Downloads và script cục bộ ngoài Git cho 4 ca runtime riêng.

```powershell
git status --porcelain
git rev-parse HEAD
$env:APP_AI_ZIP = Join-Path $HOME 'Downloads/ai-xgboost-synthetic-app-handoff.zip'
$py = '.\.venv-xgb\Scripts\python.exe'
& $py -m pytest tests/api/check_ai_metadata.py -q --tb=short
& $py -m pytest tests/api/check_ai_zip_security.py -q --tb=short
& $py -m pytest tests/api/check_ai_zip.py -q -s --tb=short
& $py -m pytest tests/app/test_replay_dashboard_e2e.py tests/app/test_inference_dashboard_e2e.py -q --tb=short
& $py -m pytest tests --ignore=tests/api/test_replay_runtime.py -q -rs --tb=short
& $py -m pip check
Get-Content ../APP-AI-COMPAT-02-evidence/runtime.py -Raw | & $py -
git diff --check
git rev-parse HEAD
git status --porcelain
```

HEAD trước và sau đều là `9a8ef79ec09a6fa8fe07c3f16509892962484b01`, cả hai lần kiểm tra working tree đều sạch. Mọi lệnh kiểm thử trả 0.

| Suite | Đạt | Bỏ qua | Cảnh báo |
|---|---:|---:|---:|
| Metadata | 19 | 0 | 2 |
| ZIP security | 20 | 0 | 0 |
| ZIP compatibility | 18 | 0 | 2 |
| Dashboard E2E trong tiến trình | 3 | 0 | 2 |
| Regression áp dụng | 680 | 3 | 2 |
| Runtime AI tách riêng | 4 | 0 | 0 |

`pip check` và `git diff --check` đạt. Không cộng các nhóm trùng. Cảnh báo deprecation FastAPI/OpenTelemetry và Starlette/httpx. Ba skip DATA cần `WIFI_ZENODO_ROOT` tại test_data08_audit.py:161, test_preprocessing_real_pkl.py:19 và test_splitter.py:193.

Loại 12 ca test_replay_runtime.py khỏi regression mặc định do fixture gọi fit. Chạy lại 11 ca trong target ZIP với bundle có sẵn. Chưa chạy test_weight_swap_rollback_and_restore vì cần fit model thứ hai. Hai ca AI riêng test_cross_version và test_reject_real_synthetic_exports_before_decode thiếu baseline cũ và export RF/FeedForward. Script runtime.py dùng bốn test AI với nguồn fixture thay bằng ZIP trong bộ nhớ. Không có kết luận cross-version.

## 1. Kiểm tra trước khi nạp

[Adapter](../../tests/api/ai_handoff.py) đọc một snapshot byte, đối chiếu SHA-256 do người nhận cung cấp trước khi mở ZIP. CRC đạt cả 14 entry, tên không trùng, SHA256SUMS.txt phủ chính xác 13 file còn lại. Đối chiếu thêm 6 original_file_hashes trong identity.json. Các hash nội bộ không thay thế digest ngoài gói. Chỉ ghi các tên cố định cần thiết ra thư mục tạm. Không extractall, không pickle, không chạy mã từ ZIP. ZIP gốc vẫn có cùng digest sau lượt chạy.

| Đối tượng | SHA-256 |
|---|---|
| ai-xgboost-synthetic-app-handoff.zip | `3684c269cc2ca5c348b5b20a2b409518aa098713dd1102a9c735473fa981b0bb` |
| manifest.json byte gốc | `9526aad1b3b89c633b2ad88ed830375fb37debae34005ebd00cc3c59dbe8c2d6` |
| xgboost.model 904405 byte, wifi-ai-model-v1 | `12803780d58a89459872c598aaa57082505915a2fd2a5299f2b9ec80e39d59b3` |
| Model đã nạp, theo loader AI | `9185e97c2e4bfaaec41d6194eadf040aaff555f5af0ad3f77a7cb5a04381049b` |
| mapping.json LF | `1733734f7530e6c714e3a0d89fda4797271ebaea87d088fbf05655a257ccd3cd` |
| state.json byte gốc | `5eac47540b651d6dd109d255181f1f018f78d893722a9110bfc625ed47bca07f` |
| state.json LF | `2e612c11a18c920e1cf88bcff6130234ddb902c7d1aead04af70f85387a29f11` |

State có 242 CRLF. Chỉ chuẩn hóa CRLF sang LF khi tính digest mapping/state cho manifest. Loader [AI](../../src/models/model_artifact.py) xác minh fingerprint model lúc nạp sau kiểm tra tĩnh. Manifest trùng identity.identity, model xgboost / synthetic-14-v1, schema và mapping 1.0, state format 2 version 2, fit_scope và execution_mode EXPERIMENTAL. Theo identity.json, source_commit `aaf0aa59be9b5533eb894db2efe23e25e39b92a3`, runtime `ab440699aa5bb05298a72f11954d1de39eaa2c67`, verified_candidate `493d45ddca9e357008634a55ad999dd8afd9d5c0`. Đây là metadata của bên giao, tách khỏi HEAD APP.

### Kiểm soát tài nguyên ZIP sau audit

| Đại lượng | Gói đã duyệt | Trần adapter |
|---|---:|---:|
| File ZIP gồm cả metadata | 600.661 byte | 1 MiB (1.048.576 byte) |
| Entry | 14 | 14, yêu cầu đúng tập tên NAMES |
| Entry lớn nhất sau giải nén | 904.405 byte | 1 MiB |
| Tổng sau giải nén, gồm SHA256SUMS.txt | 2.191.180 byte | 3 MiB (3.145.728 byte) |

Các trần làm tròn lên MiB gần nhất cho gói synthetic này, không phải giới hạn RAM của Python hoặc giới hạn cho model tương lai. Chỉ thay digest hoặc định dạng sau review độc lập. Cả harness, E2E có APP_AI_ZIP và script demo kiểm tra gói qua receive. Chế độ reference cũ đọc file rời, không mở ZIP.

1. Kiểm tra stat và file thường trước khi mở. Đọc từng 64 KiB, kiểm trần cả khi file tăng kích thước và tính SHA-256 trong lúc lưu snapshot giới hạn. Chỉ mở ZipFile trên chính snapshot đã khớp kích thước và digest ngoài gói.
2. Kiểm toàn bộ danh sách trước khi giải nén. Chỉ chấp nhận đúng 14 tên ASCII phẳng, không trùng hoặc đổi tên sau khi parser chuẩn hóa. Yêu cầu file thường DEFLATE, cờ ZIP bằng 0. Từ chối đường dẫn lạ, thư mục, symlink, mã hóa và định dạng ngoài profile. Kiểm trần khai báo từng entry và tổng.
3. Đọc luồng giải nén từng 64 KiB đến EOF để zipfile kiểm CRC. Đếm byte thực nhận từng entry và toàn bộ trước khi lưu mỗi khối. So với kích thước khai báo, sau đó đối chiếu SHA-256 của đủ 13 file với danh sách checksum. Không dùng testzip hoặc extractall.
4. Chỉ ghi sáu file tên cố định trong thư mục tạm riêng, mở độc quyền, không ghi đè. Khi có ngoại lệ, đóng và gỡ các file do lượt này tạo. Kiểm manifest trước khi ghi model cuối cùng. Không bảo đảm rollback nếu hệ điều hành bị dừng cưỡng bức.

[20 ca bảo mật](../../tests/api/check_ai_zip_security.py) gồm 3 ca đầu vào (quá trần trước mở, sai digest, tăng sau stat), 13 ca parser (quá số lượng, trùng, tên lạ, traversal hai kiểu dấu phân cách, tuyệt đối POSIX và Windows, symlink, ZIP_STORED, kích thước riêng và tổng, thiếu entry, sai checksum), 3 ca luồng giả lập vượt trần riêng/tổng hoặc lệch độ dài và 1 ca xung đột file model cuối. Các ca ZIP nhân tạo chỉ gọi parser nội bộ để kiểm lớp sau digest, không đổi trust anchor. Mọi ca kiểm tra không gọi decoder AI. Ca xung đột dùng ZIP thật và xác nhận giữ nguyên file sẵn có.

## 2. So sánh với references.json

Chế độ cũ `reference.json` dùng raw_input, expected_predictions và expected_probabilities của bộ prefitted riêng. Chế độ probe cũ chỉ có nhãn và so hai đường chạy với nhau. Không chạy hai chế độ này để thay thế oracle mới. Target ZIP yêu cầu `references.json` (số nhiều) từ AI, không gọi generator khi thiếu file. Các giá trị labels_equal, raw_prepared_equal trong batch_parity.json chỉ là khai báo của bên giao.

Trong verify_replay, ref["prepared"] lấy trực tiếp từ prepared.csv, kiểm bằng assert_array_equal trên từng lô Raw. check_vectors so cả hai đường với ma trận AI, đồng thời kiểm argmax theo class_order. Nhãn từng event so với records, không lấy từ kết quả chạy mới. Test UI ba dòng dùng Prepared cục bộ để kiểm tích hợp cũ, còn harness ZIP và HTTP hai tiến trình dùng CSV bàn giao. Nhãn dùng làm rule cảnh báo là lựa chọn demo, không phải ground truth.

[Target ZIP](../../tests/api/check_ai_zip.py) tái sử dụng [harness](../../tests/api/check_ai_compatibility.py). CSV gốc và CSV đã chuẩn bị đều 1024 × 16 float64 hữu hạn, thứ tự feature_00 đến feature_15. Dùng records và probabilities từ references.json, ghép theo chỉ số hàng bắt đầu từ 0. Kiểm probe 3 hàng đầu và kế hoạch batch_parity.json. class_order tường minh trùng mapping theo mã 0–13, Normal rồi Synthetic class 1 đến Synthetic class 13. Không suy cột từ thứ tự chữ cái. Không sinh lại giá trị kỳ vọng.

| Hàng mỗi mode | POST batch mỗi mode | Transform Raw / Prepared | Max abs delta Raw / Prepared |
|---:|---|---|---|
| 255 | 255 | 1 / 0 | 0.0 / 0.0 |
| 256 | 256 | 1 / 0 | 0.0 / 0.0 |
| 257 | 256 + 1 | 2 / 0 | 0.0 / 0.0 |
| 1024 | 4 × 256 | 4 / 0 | 0.0 / 0.0 |

Giới hạn mỗi request là 256. Kiểm đầu ra transform từng lô Raw bằng đúng prepared.csv và gửi trực tiếp Prepared. Quan sát predict_proba của adapter bằng test trong tiến trình. So toàn bộ 14 cột mỗi hàng, atol 1e-6, rtol 0 theo [AI handoff](../ai/AI_APP12_RUNTIME_HANDOFF.md). Nhãn, argmax, model, row_index, source synthetic, pin SQLite và confidence null khớp. Vector không phải trường HTTP. Retry không tăng số lần transform hoặc số hàng dự đoán.

TestClient kiểm digest/schema khai sai trả 422. Sau một hàng đã commit, đổi pin model hoặc schema trong DB test trả 409 BUNDLE_IDENTITY_MISMATCH cho cả retry và lô mới trước transform/predict. Prefix giữ nguyên, khôi phục pin trong test cho phép hoàn tất. Bản sao model thêm byte làm runtime unavailable, request control 201 chuyển thành 503 và không có event. Không sửa DB demo đang chạy.

## 3. Hai tiến trình thật

Dùng khối Python $server mục 3 [demo guide](APP_LOCAL_DEMO_GUIDE.md) với create_app, ReplayRuntimeConfig, AlertPolicy, SQLite tạm. Bỏ qua generator. expected.json tạm chỉ chiếu records từ oracle để chọn quy tắc demo theo nhãn đầu Synthetic class 8. Không hiệu chỉnh confidence, không bật anomaly hoặc predictor chính thức. Chạy Streamlit riêng với WIFI_AI_API_BASE_URL=http://127.0.0.1:18761. Token ngẫu nhiên trong bộ nhớ, không chuyển cho browser. Dùng cờ dừng phía test gửi SIGINT, chờ cả hai process thoát trước khi chạy lại.

| Lượt | API 127.0.0.1:18761, PID Uvicorn | Streamlit 127.0.0.1:18762, PID launcher | Exit API / UI |
|---|---:|---:|---|
| Ban đầu | 32248 | 4004 | 0 / 0 |
| Restart | 17620 | 41524 | 0 / 0 |

HTTP gửi nguyên byte CSV đến POST /experimental/replays. Thiếu bearer trả 401, sai model digest trả 422, đúng trả 201. Mỗi mode dùng key riêng, lần lượt 32 ký tự a và 32 ký tự b. POST /{replay_id}/batches dưới route này trả 200. Retry từng lô và đọc lại sau restart khớp toàn bộ event gồm ID và timestamp. GET trạng thái cả hai COMPLETED, committed_rows=1024 mỗi replay. Từng event có source synthetic_local_demo, mode, version, nhãn và quyết định alert khớp rule. SQLite có 2048 event_id duy nhất, 2048 replay_event_rows, SUM(alert)=182 và hai pin đúng. Cả hai tiến trình shutdown thành công, thư mục DB và bản sao artifact đã dọn.

Chrome headless 159.0.8154.59 qua Playwright kiểm KPI và chọn chi tiết theo ID trả về từ /events và /events?alert=true. ID đầy đủ dạng replay/{key}/{row_index}.

| Thời điểm | Events / Alerts / Non-alert / Rate | History / Alerts đã mở |
|---|---|---|
| Raw | 1024 / 91 / 933 / 8.9% | a×32/1023 và a×32/1017 |
| Sau Prepared | 2048 / 182 / 1866 / 8.9% | b×32/999 và b×32/997 |
| Sau restart và retry | 2048 / 182 / 1866 / 8.9% | b×32/999 và b×32/997 |

UI kiểm mẫu chi tiết, HTTP kiểm mọi hàng. Các lượt đầu selector trình duyệt timeout ở combobox, option hoặc ô grid ảo. Lượt cuối chọn theo role, kiểm KPI và JSON chi tiết, không dựa vào DOM của từng ô canvas. Không sửa UI. Chín ảnh PNG ngoài Git ở thư mục anh em APP-AI-COMPAT-02-evidence, tên {raw,first,restart}-{overview,Detection,Alert}.png. Không có log thô trong repo.

## 4. Tái lập và giới hạn

CPython 3.11.9 x64, XGBoost 3.1.3, scikit-learn 1.7.2, NumPy 2.4.6, FastAPI 0.165.0, Uvicorn 0.54.0, Streamlit 1.67.0, pytest 9.2.0. Dùng venv tích hợp đã có. Chạy từ gốc checkout, không activate.

```powershell
$env:APP_AI_ZIP = Join-Path $HOME 'Downloads/ai-xgboost-synthetic-app-handoff.zip'
$py = '.\.venv-xgb\Scripts\python.exe'
& $py -m pytest tests/api/check_ai_zip_security.py -q -s --tb=short
& $py -m pytest tests/api/check_ai_zip.py -q -s --tb=short
& $py -m pytest tests/app/test_replay_dashboard_e2e.py tests/app/test_inference_dashboard_e2e.py -q --tb=short
& $py -m pytest tests --ignore=tests/api/test_replay_runtime.py -q -rs --tb=short
& $py -m pip check
git diff --check
```

Đặt APP_AI_ZIP trước khi gọi E2E, nếu không test mặc định dùng generator cũ. Hai script điều phối cục bộ đã chạy qua stdin và lưu ngoài Git cạnh ảnh. Lệnh tương đương trên máy diễn tập dưới đây cần Node, Playwright và Chrome có sẵn. live.py dùng tên ZIP mặc định trong Downloads, cổng và đường dẫn ảnh của máy diễn tập.

```powershell
Get-Content ../APP-AI-COMPAT-02-evidence/runtime.py -Raw | & $py -
Get-Content ../APP-AI-COMPAT-02-evidence/live.py -Raw | & $py -
```

| Lệnh / lượt | Kết quả | Exit |
|---|---|---:|
| check_ai_zip.py | 18 passed, 2 warnings, gồm 11 ca runtime API dùng fixture ZIP | 0 |
| Hai module E2E Dashboard | 3 passed, 2 warnings | 0 |
| Regression mặc định trừ module tự fit | 680 passed, 3 skipped, 2 warnings | 0 |
| runtime.py | 4 passed trong profile XGBoost riêng | 0 |
| live.py cuối | HTTP và browser đạt, hai lượt process | 0 |
| pip check và git diff --check | Không có lỗi dependency hoặc whitespace, Git cảnh báo LF/CRLF | 0 |

Không cộng các suite trùng. Hai cảnh báo FastAPI/OpenTelemetry và Starlette/httpx. Ba skip DATA do thiếu WIFI_ZENODO_ROOT tại test_data08_audit.py:161, test_preprocessing_real_pkl.py:19, test_splitter.py:193.

- Không chạy nguyên module test_replay_runtime.py vì fixture mặc định fit model. Target ZIP dùng lại 11/12 ca. Ca weight swap cần hai model khác trọng số và tự fit, **NOT RUN**. Đổi pin không chứng minh hot swap hai model thực.
- runtime.py dùng ImportGuard và thay nguồn fixture trong bộ nhớ bằng prefitted_files cho transform_and_pin, denied_families, identity_and_order, tampering_and_format của [runtime AI](../../tests/models/check_xgboost_runtime.py). Không sửa AI. Hai ca cross_version và reject_real_synthetic_exports_before_decode **NOT RUN** vì thiếu baseline cũ cùng export RF/FeedForward. Không kết luận parity xuyên phiên bản.
- Không có lỗi regression trong phạm vi đã chạy. Chưa có bằng chứng official DATA, calibration hay nghiệm thu sản phẩm. G2/G3/G4 vẫn BLOCKED.

## 5. Đối chiếu trước commit ngày 15/12/2026

Lượt audit trên `4d4e847` cùng thay đổi COMPAT-02 trước giới hạn ZIP. Chạy compatibility, E2E, regression, pip và runtime.py ở mục 4, thêm `& $py -m pytest tests --collect-only -q` để đối chiếu. Target security chỉ chạy từ mục 6. Thu thập 695 ca. Baseline lịch sử 692 đạt + 3 skip. Loại 12 ca tests/api/test_replay_runtime.py vì fixture gốc gọi fit, còn 683 ca = 680 đạt + 3 skip. Không có failure, xfail hay skip bổ sung.

| Ca được loại ở lượt mặc định | Số | Đối chiếu ở target ZIP |
|---|---:|---|
| test_runtime_parity_and_retry | 4 | raw/prepared × 1/256, đạt |
| test_bad_startup_disables_only_replay | 4 | artifact_path, manifest_path, mapping_path, state_path, đạt |
| test_identity_change_before_batch_and_on_guard_exit | 2 | mapping_path, state_path, đạt |
| test_prepared_order_and_incomplete_stored_pin | 1 | Đạt |
| test_weight_swap_rollback_and_restore | 1 | Không chạy, cần fit model thứ hai |

Target ZIP tường minh gồm 11 ca dùng lại ở trên và 7 ca khác (4 kích thước, đổi cột, lỗi byte export, drift sau prefix). Lượt audit đạt 18/18 trong 11,95 giây. E2E riêng 3/3 trong 6,19 giây, nằm trong 680 ca đạt của regression 37,14 giây. Runtime riêng 4/4 trong 3,571 giây. Hai ca AI chưa chạy ở mục 4 thuộc unittest riêng, không thuộc 695 ca. Pip check đạt. Các lệnh trả 0. Không chạy lại check_ai_compatibility.py độc lập vì ZIP dùng adapter mới, không có reference.json cũ.

### Đối chiếu tiến trình và ảnh

Lượt audit chạy bản sao trong bộ nhớ của live.py, giữ nguyên nghiệp vụ, tách ảnh, in đường dẫn DB và kiểm exit khi dừng. Lệnh dùng ở máy diễn tập, thư mục đích phải chưa tồn tại:

```powershell
$dir='../APP-AI-COMPAT-02-evidence'
if(Test-Path "$dir/audit"){throw 'Existing audit evidence'}
$code=(Get-Content "$dir/live.py" -Raw).Replace("APP-AI-COMPAT-02-evidence'","APP-AI-COMPAT-02-evidence/audit'").Replace("stop=root/step","stop=root/step;print('DB',root/'events.db',flush=True)").Replace("assert token.encode() not in log","assert token.encode() not in log and p.returncode==0")
$code | .\.venv-xgb\Scripts\python.exe -
```

Script gọi `[sys.executable, "-c", watch + code]` cho từng tiến trình. API dùng nguyên khối $server ở mục 3 của hướng dẫn, uvicorn.run trên 127.0.0.1:18761 với access_log=False. UI dùng runpy.run_module với argv `streamlit run src/app/main.py --server.address=127.0.0.1 --server.port=18762 --server.headless=true --browser.gatherUsageStats=false`. Cùng DEMO_DIR cho API qua hai lần, đường dẫn quan sát ở cả hai là `%TEMP%\tmp6f8w849o\events.db` trong sandbox. Uvicorn PID 42952 rồi 11256, launcher UI 37344 rồi 16216. Cả bốn exit 0, tiến trình điều phối exit 0. Thư mục tạm đã dọn.

Trước và sau restart, đếm SQLite 2048 dòng, 2048 ID khác nhau, 2048 mapping và 182 cờ alert. Mọi event retry khớp bản ghi giữ trong bộ nhớ. Raw ở lượt audit mở a×32/999 và a×32/997, sau Prepared và restart mở b×32/999 và b×32/997. Không cố định ID đầu trang giữa các lần tạo DB mới.

Đã xem 9 ảnh gốc và 9 ảnh audit ngoài Git. Ảnh gốc ghi lúc 13:58:24–13:58:46 giờ máy, phù hợp thứ tự chạy. SHA-256 ảnh Detection giống nhau trước/sau restart (tiền tố 9725124D0BD0), Alert cũng vậy (273277F87589). Ảnh Overview chụp sau khi cuộn tới bảng, không hiển thị thẻ KPI. Số KPI do Playwright kiểm trong DOM trước khi cuộn. Không thấy bearer hoặc secret trên ảnh. ID replay là khóa synthetic hiển thị, không phải bearer. Script kiểm token ngẫu nhiên không xuất hiện trong stdout/stderr thu từ hai dịch vụ trước khi in phần cuối. Không lưu log đầy đủ hoặc bằng chứng có chữ ký, không chứng nhận mọi log bên ngoài. Hai script và ảnh chỉ có trên máy diễn tập, không thể chạy lại phần browser chỉ từ checkout Git.

## 6. Xác minh sau khi giới hạn ZIP

**Low — ZIP resource consumption: CLOSED** trong adapter test cho gói đã ghim. Ngày 15/12/2026, trên `4d4e847` cùng thay đổi chưa commit bổ sung giới hạn ZIP, chạy các lệnh security, compatibility, E2E, regression, pip và runtime.py của mục 4. Không chạy lại live.py, bằng chứng trình duyệt thuộc lượt trước. Hai target check_ai_zip*.py cần gọi riêng vì pytest mặc định không thu thập chúng.

| Lượt sau sửa | Kết quả | Exit |
|---|---|---:|
| ZIP security | 20 passed, 2,56 giây | 0 |
| ZIP thực | 18 passed, 2 warnings, 9,87 giây, sai số lớn nhất 0.0 cả 8 tổ hợp | 0 |
| Dashboard E2E | 3 passed, 2 warnings, 5,45 giây | 0 |
| Regression áp dụng | 680 passed, 3 skipped, 2 warnings, 35,75 giây | 0 |
| Runtime AI tách riêng | 4 passed, 2,243 giây | 0 |
| pip check và git diff --check | PASS | 0 |

Các loại trừ và nguyên nhân giữ nguyên như mục 4–5. SHA-256 của ZIP gốc sau kiểm thử trùng digest mục 1. Không thay đổi quyết định G2/G3/G4/G5 hoặc phạm vi EXPERIMENTAL.

## 7. APP-AI-COMPAT-03 — Xử lý review P3 của PR #36

Ngày 15/12/2026, HEAD và remote-tracking branch cùng ở `70d67dcaff506dc383950d71e1abc6b18bd354d0`, working tree sạch trước sửa. Kết quả mục này áp dụng cho HEAD đó cộng thay đổi chưa commit. Các mục trước là bằng chứng lịch sử.

| Finding | Contract đã đối chiếu | Xử lý và bằng chứng |
|---|---|---|
| P3-1 — metadata của oracle | [AI runtime](../../tests/models/check_xgboost_runtime.py) yêu cầu baseline_versions đúng bằng {"torch":"2.8.0+cpu","skops":"0.13.0"} trong reference.json. [Fixture nguồn](../../tests/models/fixtures/app12_model_artifact.py) lưu model_version trên từng prediction. | Đã sửa. Kiểm metadata trước ReplayRuntimeConfig.load. So ba digest với manifest ở reference cũ. Kiểm từng model_name, model_version và nhãn thuộc class_order trên cả expected_predictions và records. Phiên bản baseline mô tả môi trường nguồn, không yêu cầu cài Torch/Skops ở APP. |
| P3-2 — định dạng và nguồn Prepared | ZIP thực có references.json và prepared.csv, không khai báo baseline_versions hoặc version của adapter. Model version của manifest là synthetic-14-v1. | Đã xác nhận đường đọc Prepared có sẵn tại HEAD này. Thêm policy APP `app-xgboost-synthetic-zip/v1` trên receive, từ chối version khác trước khi mở file. Không thêm field cho ZIP. Giữ nguyên pin SHA-256, 14 tên và các trần mục 1. |

Trong target ZIP, [adapter](../../tests/api/ai_handoff.py) đọc prepared.csv đã kiểm digest. [Harness](../../tests/api/check_ai_compatibility.py) so từng lô Raw sau transform với các hàng CSV cùng ordinal bằng assert_array_equal, rồi đưa chính ma trận CSV qua đường Prepared. Không tạo lại nhãn hay vector. Kết quả cả hai mode ở 255, 256, 257 và 1024 hàng có max absolute error 0.0 so với references.json.

[Test metadata](../../tests/api/check_ai_metadata.py) gồm 1 control schema và 18 ca âm: 7 baseline thiếu/sai cấu trúc hoặc giá trị, 5 lỗi version/name/label từng hàng, 3 digest mâu thuẫn, 2 lỗi version tại hàng cuối ZIP và 1 version adapter không hỗ trợ. Fixture schema tạm sao chép ba hàng oracle đã xác minh. Ca ZIP âm chỉ thay bản sao record trong RAM và gọi validator, không sửa archive hay thay pin. Tất cả 19 ca kiểm runtime loader, decoder và predict_proba không được gọi. Đây chưa phải nghiệm thu chéo phiên bản trên bộ prefitted cũ.

```powershell
$env:APP_AI_ZIP = Join-Path $HOME 'Downloads/ai-xgboost-synthetic-app-handoff.zip'
$py = '.\.venv-xgb\Scripts\python.exe'
& $py -m pytest tests/api/check_ai_metadata.py tests/api/check_ai_zip_security.py -q -s --tb=short
& $py -m pytest tests/api/check_ai_zip.py -q -s --tb=short
& $py -m pytest tests/app/test_replay_dashboard_e2e.py tests/app/test_inference_dashboard_e2e.py -q --tb=short
& $py -m pytest tests --ignore=tests/api/test_replay_runtime.py -q -rs --tb=short
& $py -m pip check
Get-Content ../APP-AI-COMPAT-02-evidence/runtime.py -Raw | & $py -
git diff --check
```

Python 3.11.9, các lệnh đều trả mã thoát 0.

| Lượt P3 | Kết quả |
|---|---|
| Metadata + ZIP security | 19 + 20 passed |
| ZIP compatibility | 18 passed |
| Dashboard E2E | 3 passed |
| Regression áp dụng | 680 passed, 3 skipped |
| Runtime XGBoost riêng | 4 passed |
| pip check và git diff --check | PASS |

Hai cảnh báo deprecation mỗi lượt pytest. Ba skip DATA và các giới hạn ở mục 4–5 vẫn giữ nguyên, gồm cả phụ thuộc script runtime.py ngoài Git. Không chạy lại browser trong lượt P3. Chỉ nghiệm thu SYNTHETIC / EXPERIMENTAL. G2/G3/G4 BLOCKED, G5 NOT APPROVED, official inference DISABLED.
