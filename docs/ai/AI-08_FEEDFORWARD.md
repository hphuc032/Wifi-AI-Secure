# AI-08 FeedForward trên fixture tổng hợp

AI-08 preparation dựa trên bản hardening AI-07. Adapter PyTorch chạy trên CPU và nhận schema có thứ tự từ `TrainingConfig`. Cả binary và multiclass đều có một logit cho mỗi lớp canonical. Nhãn chuỗi được mã hóa theo class order cho CrossEntropyLoss và giải mã theo cùng thứ tự. Dự đoán dùng lớp xuất hiện trước khi probability bằng nhau. Softmax trả probability chưa hiệu chuẩn.

Mạng mặc định gồm hai lớp ẩn 32 và 16, mỗi lớp dùng BatchNorm, ReLU và Dropout 0.1. Adam dùng learning rate 0.01. Cấu hình mặc định 40 epochs, patience 6, batch size 16 và một CPU thread. BatchNorm ghép batch cuối có một mẫu vào batch liền trước, tăng tối đa một hàng so với batch size để giữ đủ mẫu. Khi chọn `class_weight="balanced"`, trọng số chỉ tính từ tần suất lớp trong Train. Giới hạn cấu hình gồm 4 lớp ẩn, 256 node mỗi lớp, 200 epochs, 256 hàng mỗi batch cơ sở và 4 threads. Trình chạy thử nghiệm giả định thực thi tuần tự vì giới hạn thread và RNG là trạng thái theo tiến trình.

## Train và Validation

`train_feedforward` kiểm tra hai split trước khi fit, chạy gradient update bằng Train và đo Validation loss không trọng số trong eval mode với `torch.inference_mode()`. Lượt tốt nhất theo Validation loss được sao chép trong RAM, gồm cả BatchNorm buffers, và khôi phục trước inference. Không fit scaling. Không có đối số Test. Dữ liệu tổng hợp và preprocessor thực tế do DATA bàn giao thuộc hai luồng riêng.

AI-04 dùng lại provenance và metrics. Metadata ghi seed, schema, mapping, Git SHA, dependency, config, lịch sử Validation loss và epoch được chọn. `fit_wall_ms` đo toàn bộ fit, gồm các lượt Validation dùng để chọn checkpoint. `inference_latency_ms` chỉ là thời gian smoke predict một batch. Không tạo model artifact hoặc event.

## Chạy độc lập từ thư mục gốc

Dùng môi trường riêng Python 3.11.9. Cài stack ML trong [AI-07](AI-07_XGBOOST.md) và PyTorch 2.8.0. Sau đó chạy:

```powershell
python -B -m unittest discover -s tests/models -v
$env:PYTHONPATH = (Get-Location).Path
python -B tests/models/run_ai08_experiment.py
```

Script so sánh RF, XGBoost và FeedForward với seed 42, 144 hàng Train và 60 hàng Validation trên mỗi fixture. Hai fixture gồm trường hợp tách lớp và chồng lấn thêm nhiễu. Bản JSON lưu đầy đủ metrics theo lớp, confusion matrix, AUC/AP, FPR, thời gian fit và latency. Những số đo này chỉ mô tả fixture tổng hợp.

AI-08 chính thức chờ review và nghiệm thu các bước trước theo master plan, dependency policy và bàn giao DATA đã xác minh. AI-09 dùng luồng anomaly riêng, với nhãn Normal canonical, Normal-only Train và threshold chỉ chọn trên Validation.

### Kết quả kiểm thử và thử nghiệm

Python 3.11.9 Windows và PyTorch 2.8.0+cpu đạt 36/36 test, exit 0. AI-07 baseline đạt 32/32 và hardening đạt 33/33. Python 3.13.9 chạy 33/33 test đến AI-07, còn full AI-08 chờ wheel PyTorch vì hai lượt tải mất kết nối. Wheel 3.11 tải từ PyPI được xác minh SHA-256 trước khi cài. Stack ML giữ phiên bản ghi ở AI-07.

| Fixture | Model | Macro F1 | FPR | ROC-AUC | AP | Fit ms | Predict ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| separated | random_forest | 1.0000 | 0.0000 | 1.0000 | 1.0000 | 395.81 | 6.89 |
| separated | xgboost | 0.9677 | 0.0000 | 1.0000 | 1.0000 | 260.03 | 11.15 |
| separated | feedforward | 1.0000 | 0.0000 | 1.0000 | 1.0000 | 48289.46 | 3.93 |
| overlap | random_forest | 0.5755 | 0.1389 | 0.8269 | 0.6465 | 358.76 | 7.23 |
| overlap | xgboost | 0.6209 | 0.1389 | 0.8254 | 0.6488 | 134.37 | 3.18 |
| overlap | feedforward | 0.6852 | 0.1667 | 0.8535 | 0.7150 | 650.06 | 0.94 |

- separated, random_forest. Confusion matrix `[[36,0,0],[0,16,0],[0,0,8]]`. P/R/F1/support theo class order: 1.0000/1.0000/1.0000/36, 1.0000/1.0000/1.0000/16, 1.0000/1.0000/1.0000/8.
- separated, xgboost. Confusion matrix `[[36,0,0],[0,16,0],[0,1,7]]`. P/R/F1/support theo class order: 1.0000/1.0000/1.0000/36, 0.9412/1.0000/0.9697/16, 1.0000/0.8750/0.9333/8.
- separated, feedforward. Confusion matrix `[[36,0,0],[0,16,0],[0,0,8]]`. P/R/F1/support theo class order: 1.0000/1.0000/1.0000/36, 1.0000/1.0000/1.0000/16, 1.0000/1.0000/1.0000/8. Khôi phục epoch 14/20.
- overlap, random_forest. Confusion matrix `[[31,5,0],[9,4,3],[0,3,5]]`. P/R/F1/support theo class order: 0.7750/0.8611/0.8158/36, 0.3333/0.2500/0.2857/16, 0.6250/0.6250/0.6250/8.
- overlap, xgboost. Confusion matrix `[[31,5,0],[7,6,3],[0,3,5]]`. P/R/F1/support theo class order: 0.8158/0.8611/0.8378/36, 0.4286/0.3750/0.4000/16, 0.6250/0.6250/0.6250/8.
- overlap, feedforward. Confusion matrix `[[30,6,0],[6,10,0],[0,4,4]]`. P/R/F1/support theo class order: 0.8333/0.8333/0.8333/36, 0.5000/0.6250/0.5556/16, 1.0000/0.5000/0.6667/8. Khôi phục epoch 7/13.

Tập tin báo cáo dùng hàng nhãn thật và cột dự đoán theo class order. Fit lần đầu bao gồm chi phí khởi tạo runtime, đặc biệt khi Adam được gọi lần đầu. Các lượt chạy là smoke, chưa đo warm-up lặp hoặc benchmark.

## Hardening checkpoint

Từ bản hardening, checkpoint chọn theo Macro F1 Validation trên toàn bộ canonical class order, kể cả lớp thiếu support (F1 bằng 0). Khi Macro F1 bằng nhau, chọn loss Validation thấp hơn. Nếu cả hai bằng nhau, giữ epoch sớm nhất. Min delta bằng 0, patience giữ nguyên. Các mô tả và số đo loss-only ở trên lưu lịch sử của baseline preparation.

Cấu hình synthetic 32/16, BatchNorm cả hai lớp, dropout 0.10, Adam 0.01 và batch 16 được giữ nguyên. Ứng viên AWID3 trong AI-00 là 512/256/128, BatchNorm hai lớp đầu, dropout 0.30/0.30/0.20, Adam 0.001 và batch 256. Ứng viên này cần schema và preprocessing do DATA bàn giao. Prototype hiện giới hạn 256 node mỗi lớp.
