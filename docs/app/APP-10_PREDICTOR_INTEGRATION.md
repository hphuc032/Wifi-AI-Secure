# APP-10 — Chuẩn bị tích hợp Predictor

## Kiến trúc và interface

`src/api/predictor_integration.py` cung cấp ranh giới độc lập cho Application. Caller cung cấp một implementation qua `PredictorAdapter(predictor, expected=metadata)`. `expected` đại diện cho metadata đã được xác nhận khi bàn giao. Bundle cung cấp metadata riêng qua thuộc tính `Predictor.metadata`. Adapter kiểm tra cả hai trước khi chấp nhận bundle. Kiểu artifact và cách load thuộc implementation phía AI.

`Predictor.predict(features)` nhận tuple các hàng theo vị trí và trả về một sequence gồm `PredictionRecord` hoặc mapping theo prediction contract. Mỗi hàng có đúng một record tại cùng vị trí. Adapter chuyển từng hàng thành tuple, giữ nguyên thứ tự cột, thứ tự hàng và hàng trùng, rồi trả record theo thứ tự predictor trả về. Contract hiện không có ID tương quan trên record, nên adapter kiểm tra được số lượng nhưng không thể tự chứng minh predictor đã ghép đúng từng hàng. AI cần kiểm thử quy ước vị trí trên bundle được bàn giao.

Adapter hiện chỉ được gọi trong test. APP-09 MockPredictor, APP-08 Alert Rules, APP-07 EventService, APP-04 SQLite, các route event, Dashboard và Alert Management tiếp tục chạy qua các entry point hiện hành.

## Metadata và validation

- Bundle khai báo `model_name`, `model_version`, `feature_schema_version`, `preprocessing_version`, danh sách cột có thứ tự và dtype, nhãn canonical, trạng thái calibration, cùng metadata anomaly hoặc `None`. Tên cột và nhãn phải khác rỗng, không trùng nhau trong từng danh sách. Model/version và toàn bộ metadata phải khớp với cấu hình dự kiến tại thời điểm inject.
- `FeatureBatch` mang hai version, tên cột và các hàng đã qua preprocessing. Tên cột thiếu, thừa, trùng hoặc sai thứ tự đều bị từ chối. Chiều rộng và dtype từng giá trị được kiểm tra theo metadata. Preparation sử dụng Python `int` và `float` hữu hạn theo đúng dtype đã khai báo, với list hoặc tuple cho cột và hàng. Việc chuyển từ kiểu dữ liệu của preprocessor sang định dạng này thuộc điểm nối sau bàn giao. Batch rỗng có schema hợp lệ trả `[]` trước bước gọi predictor.
- Output phải có đúng số record. Adapter dùng `PredictionRecord` hiện hành để kiểm tra shape, kiểu và giá trị, kể cả với instance đã được tạo sẵn. Mỗi record phải khớp model/version và dùng nhãn canonical từ bundle. Nếu bất kỳ record nào lỗi, caller nhận lỗi cho cả batch.
- Confidence có thể vắng mặt hoặc `None`. Khi có giá trị, trường này phải là số hữu hạn trong [0, 1] và metadata phải xác nhận calibration cho đúng model/version. `anomaly_score` giữ giá trị hữu hạn riêng và cần metadata khai báo chiều `higher` hoặc `lower` cùng giới hạn dưới/trên bao gồm hai đầu mút. Mỗi giới hạn có thể là `None` để biểu thị không có chặn ở phía đó. Adapter không sinh confidence từ anomaly score. Cả hai trường tùy chọn đều có thể được lược bỏ bằng `model_dump(exclude_none=True)`.

## Xử lý lỗi

- `PredictorUnavailable` khi caller không có implementation để inject. Predictor có thể phát sinh cùng exception khi tạm thời không phục vụ được.
- `PredictorMetadataError` khi metadata sai cấu trúc hoặc khác metadata dự kiến. `PredictorInputError` khi batch sai schema, version, thứ tự hoặc dtype. Cả hai xảy ra trước inference.
- `PredictorOutputError` khi kiểu batch, số record, cấu trúc record, model/version, nhãn hoặc tín hiệu không hợp lệ. Với lỗi theo record, thông báo chứa vị trí bắt đầu từ 0.
- Exception do implementation phát sinh được truyền nguyên trạng. Adapter không retry và không có fallback. Adapter chỉ trả prediction cho caller, không tạo event, chạy Alert Rules hay ghi SQLite.

## Trạng thái bàn giao

Đã đối chiếu các ref trên origin. AI-07 prep (`aad202d`) có interface classifier trả nhãn, RF/XGBoost có `predict_proba`, và interface anomaly tách riêng trả điểm. Tài liệu AI-07 mô tả kết quả từ fixture tổng hợp. Nhánh DATA (`5008166`) đã có nền tảng preprocessing fit trên Train, với schema và split chính thức còn chờ dữ liệu thật. Chưa thấy bằng chứng nghiệm thu S0, G2 hoặc G3 trong các ref đã kiểm tra.

- **S0.** DATA, AI và APP cần xác nhận feature order, dtype, canonical label mapping, model input/output, prediction/event contract và ý nghĩa các trường tùy chọn. Preparation tái sử dụng schema APP hiện tại.
- **G2.** DATA cần bàn giao manifest Train/Validation/Test, seed, chiến lược split, kết quả kiểm tra leakage, preprocessor đã fit trên Train, phiên bản preprocessing và schema đầu ra có thứ tự. Validation/Test dùng transform và bundle AI cần khớp metadata DATA.
- **G3.** AI cần bàn giao Predictor API trả canonical records, artifact và model/version, metadata khớp G2, label mapping, output schema, bằng chứng calibration nếu có confidence, chiều và miền điểm nếu có anomaly, cùng báo cáo evaluation tái lập. Việc load model, nối predictor thật và xác minh prediction trên bundle thực chờ xác nhận các gate.

## Bằng chứng kiểm thử

Các lệnh Python chạy trong `.venv` trên Python 3.11.9. Baseline trước chỉnh sửa tại `d024954` đạt 183/183. Regression `python -m pytest tests -v` đạt 224/224, gồm 41 ca mới dùng fake predictor và dữ liệu tổng hợp. Cả hai lần có một cảnh báo Starlette TestClient về httpx. Các ca mới kiểm tra injection, thứ tự, hàng trùng, batch rỗng, metadata, input/output lỗi, trường tùy chọn, ngoại lệ, schema event và sự cách ly với SQLite/Alert Rules.

`python -m pip check`, `python -m compileall -q src tests` và `git diff --check` đều đạt. Bằng chứng này xác nhận phần preparation. Nghiệm thu inference thực tế phụ thuộc bundle G3.
