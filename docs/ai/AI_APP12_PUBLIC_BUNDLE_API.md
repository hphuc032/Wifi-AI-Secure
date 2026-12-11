# AI–APP-12.2 Public VerifiedReplayBundle API

Phạm vi **EXPERIMENTAL**. AI baseline 84782cd3f6f045466ee9a83b2ef962cff0d8f597, APP/DATA snapshot ad9813963a7657c7d0d9640c75717826a44ec2c1. API dùng model đã fitted từ cấu hình đáng tin cậy.

## Public API

| API | Hành vi |
|---|---|
| VerifiedReplayBundle.load(mapping_path, state_path, model=..., expected=..., model_training_source="synthetic") | Sao chép model fitted vào runtime riêng, nạp mapping và fitted state từ bytes đã xác minh, verify toàn bộ bundle trước khi trả về. |
| identity | Frozen VerifiedBundleIdentity được pin khi load. Dùng dataclasses.asdict để serialize đầy đủ, gồm execution_mode. Khi đọc lại, validate dữ liệu persisted rồi tạo lại typed identity. |
| verify_identity(expected) | So expected từ startup hoặc replay storage với bundle đang dùng. verify(expected) giữ tương thích cho caller hiện có. |
| mapping_metadata | Snapshot kiểu dict của mapping đã parse, tách khỏi dữ liệu nội bộ. |
| preprocessing_metadata | Snapshot kiểu dict của fitted DATA state, gồm schema, feature order, phiên bản, config và fit metadata. |
| verified_batch(expected) | Context manager đồng bộ giữ một RLock xuyên verify, transform và predict. Kiểm tra lại trước khi trả quyền cho APP commit. |
| transform_raw(matrix, feature_names=...) | Nhận numpy.ndarray float64 N×16 và đúng thứ tự feature_00…feature_15. Verify rồi gọi DATA transform một lần. Trả TransformResult. |
| predict_transformed(result) | Nhận đúng DATA TransformResult, đối chiếu tên cột, thứ tự và fitted metadata; kiểm tra hàng hữu hạn trước khi predict. |
| predict_raw(matrix, feature_names=...) | Verify, transform đúng một lần rồi predict dưới cùng lock. |
| metadata và predict(features) | Giữ giao diện APP Predictor hiện có. predict nhận các hàng đã chuẩn bị sau khi APP adapter validate FeatureBatch. |

## Runtime integrity

Bundle giữ bản sao sâu riêng của adapter đã fitted, được verify trên bản sao thực sự dùng để predict. Model do caller giữ có thể thay đổi mà bundle cũ vẫn dự đoán theo snapshot cũ. Nếu caller tạo bundle khác với model đã đổi, bộ kiểm tra đối chiếu fingerprint với pin cũ và từ chối. Bind processor riêng ở lúc load từ đúng bytes mapping/state đã hash. Bundle không expose model, processor hoặc thao tác fit/fit_transform, và chặn reinitialize. Metadata và các kết quả transform trả ra là dữ liệu cách ly với runtime.

RLock tuần tự hóa các thao tác trên cùng bundle. APP cần giữ context xuyên qua nhánh transform và inference của từng request, đồng thời dùng đúng bundle đó khi khởi tạo PredictorAdapter. Kiểm fingerprint, mapping checksum, state checksum và live fitted state được bổ sung trước/sau inference. Drift phát hiện sau prediction phải loại kết quả trước persistence.

Runtime snapshot và lock bảo vệ qua public API trong một tiến trình đáng tin cậy. Python reflection, monkey-patching, native memory và tác vụ sửa trực tiếp private state nằm ngoài cơ chế cách ly này. Lock theo bundle, không đồng bộ hóa file writers hoặc tiến trình khác. Sử dụng file mapping/state chỉ đọc trong deployment và model nguồn đã ổn định tại thời điểm snapshot. Không giữ context qua await hoặc chuyển thread. Các caller cần giữ input/result ổn định trong lúc gọi. RLock không điều phối cấu hình thread toàn tiến trình của các tác vụ Torch độc lập hoặc bundle khác. Deep copy và xác minh lặp lại thêm chi phí bộ nhớ và latency; chưa benchmark. Nếu backend chuẩn hóa fitted state khi sao chép (ví dụ dạng base score scalar của XGBoost multiclass), bundle kiểm fingerprint trên snapshot và từ chối khi digest đổi. Hãy provision state ở dạng ổn định và phát hành fingerprint cùng version backend.

Mapping/state tiếp tục dùng SHA-256 chuẩn hóa CRLF → LF. Trong AI preparation, trường model_artifact_sha256 vẫn mang fingerprint wifi-ai-loaded-model-v1 của fitted state. Fingerprint này phân biệt với SHA-256 của bytes file model. API nhận model fitted đã provisioned và chưa xác minh SHA-256 của file model. model_training_source="synthetic" là khai báo, không cấp bằng chứng training độc lập.

## Hướng dẫn tích hợp cho Tiến Đạt

```python
from dataclasses import asdict
from src.models.verified_replay_bundle import VerifiedReplayBundle

bundle = VerifiedReplayBundle.load(
    mapping_path, state_path,
    model=approved_fitted_model,
    expected=deployment_identity,
    model_training_source="synthetic",
)
pin_to_store = asdict(bundle.verify_identity(deployment_identity))

# Raw hoặc prepared nhận qua manifest.input_mode đã validate.
# Bridge và ExperimentalInference được cấu hình lúc startup.
# ExperimentalInference nhận chính bundle ở trên làm predictor.
with bundle.verified_batch(identity_from_replay_storage):
    if input_mode == "raw":
        result = bundle.transform_raw(raw_matrix, feature_names=raw_names)
    else:
        result = validated_prepared_result
    batch = bridge.prepare(result)
    events = inference.prepare_replay_events(
        batch, source=source, replay_id=replay_id, start_row=start_row,
    )
# APP commit events sau khi context thoát thành công.
```

Trong prepared, APP validate schema, dtype, thứ tự và provenance đã khai báo với pin đã lưu trước khi tạo TransformResult. Metadata phù hợp không chứng minh nguồn dòng CSV; chỉ gắn metadata từ bundle sau khi APP đã đối chiếu provenance của input. Dùng bridge cho adapter khi đi qua APP inference. Caller AI trực tiếp có thể dùng predict_transformed(result) để kiểm full fitted metadata. Với nhánh APP dùng bridge, đối chiếu result.metadata với bundle.preprocessing_metadata trước bridge vì bridge kiểm subset metadata.

Create và idempotent create verify bằng trusted deployment identity, rồi lưu pin từ kết quả verify. Trước batch mới hoặc mọi retry, vào verified_batch bằng pin server-side, kể cả trường hợp chỉ trả lại batch đã commit. Nếu guard thất bại, từ chối request trước khi ghi event hoặc đổi trạng thái replay; giữ committed prefix. Không dựng expected từ request hoặc caller_attestation. Giới hạn 256 hàng và transaction thuộc APP. APP chưa được wire vào replay endpoint trong thay đổi này.

## Dependency closure

AI runtime: src/models/verified_replay_bundle.py, experimental_predictor.py, base.py, feature_fusion_input.py, random_forest.py, xgboost_classifier.py, feedforward.py và src/training/validation.py. NumPy và scikit-learn, XGBoost hoặc PyTorch theo model đã provisioned. DATA runtime dùng feature_mapping.py, feature_schema.py và preprocessing.py; mapping và state do DATA cung cấp. AI chỉ dùng module DATA tại load/transform và giữ protocol APP hiện có. Trong snapshot kiểm thử, bridge/adapter/inference/SQLite và replay routes đến từ APP HEAD nêu trên.

## Regression

| Runtime | pytest | pip check | compileall |
|---|---|---|---|
| Python 3.11.9 | 189 passed, 188 subtests passed, exit 0 | No broken requirements, exit 0 | exit 0 |
| Python 3.13.9 | 189 passed, 188 subtests passed, exit 0 | No broken requirements, exit 0 | exit 0 |

Hai lượt có hai cảnh báo deprecation từ OpenTelemetry và Starlette/httpx. Stack kiểm thử chính gồm NumPy 2.4.6, scikit-learn 1.7.2, XGBoost 3.1.3, PyTorch 2.8.0 CPU và pytest 9.2.0. Snapshot lấy APP/DATA từ git archive tại APP SHA, overlay src/models, src/training, src/evaluation và tests/models từ AI baseline rồi áp dụng ba file AI thay đổi. Các source/test file trong snapshot được so SHA-256 với working copy.

```text
python -B -m pytest tests/models tests/api/test_experimental_replay.py tests/api/test_replay_repository.py tests/api/test_experimental_inference.py tests/api/test_data_predictor_bridge.py tests/api/test_predictor_integration.py tests/app/test_csv_replay.py -q -p no:cacheprovider
python -m pip check
python -B -m compileall -q src/models src/training src/evaluation tests/models
git diff --check
```

Chạy pytest và pip bằng runpy tương đương các lệnh module trên để nạp dependency từ các thư mục tạm của từng runtime. git diff --check exit 0.

Regression mở rộng trên RF, XGBoost và FeedForward dùng fixture tổng hợp, không huấn luyện model chính thức. Kiểm raw một transform, prepared không transform, parity 513 hàng so với chunk 256+256+1, checksum mismatch, snapshot ownership, live backend drift, bundle replacement/retry, giữ original bundle, concurrency cùng bundle, metadata và identity serialization. Persistence spy kiểm rằng kiểm tra identity thất bại không gọi persist. APP route/repository regression chạy trên wiring APP hiện có. Tích hợp guard mới vào replay endpoint và xác nhận transaction với model swap vẫn thuộc handoff APP. G2/G3/G4 chưa được nghiệm thu.
