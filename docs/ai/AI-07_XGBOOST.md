# AI-07 XGBoost synthetic preparation

`XGBoost` dùng XGBClassifier CPU hist, binary:logistic cho hai lớp và multi:softprob cho nhiều lớp. Mặc định 64 trees, depth 4, learning rate 0.1, subsample và colsample_bytree 1, reg_alpha 0, reg_lambda 1 và một worker. Config giới hạn 256 trees, depth 12 và tối đa 4 workers.

`train_xgboost` nhận TrainingConfig, Train và Validation dưới dạng Split, SHA checkout và normal_label rõ ràng. Validation được kiểm tra schema trước fit và chỉ dùng để đánh giá sau fit. Không dùng early stopping hay tuning. Nhãn canonical được encode thành ID 0..K-1 theo class order. Mapping nguồn nếu cung cấp được giữ riêng trong `source_label_mapping`. Bên gọi vẫn cung cấp nhãn chuỗi canonical. Adapter trả score chưa hiệu chuẩn theo class order và giải đồng điểm bằng lớp đứng trước, giống RF. AI-04 sử dụng provenance protocol của model để đối chiếu seed, schema, model identity, config và mapping nội bộ XGBoost. Kết quả JSON ghi probability semantics và normal_label.

## Cài đặt và chạy

Trong môi trường riêng Python 3.11.9 hoặc 3.13.9, chạy:

```powershell
python -m pip install scikit-learn==1.7.2 numpy==2.4.6 scipy==1.16.3 joblib==1.5.3 threadpoolctl==3.6.0 xgboost==3.1.3
python -B -m unittest discover -s tests/models -v
$env:PYTHONPATH = (Get-Location).Path
python -B tests/models/run_ai07_experiment.py
```

Suite đạt 32/32 trên cả hai runtime và 32/32 trên 3.11.9 khi import cùng FastAPI 0.165.0, Streamlit 1.67.0, pandas 3.1.1. Kiểm tra này ở cấp runtime. Các test truyền sentinel vào hai vị trí Test, kiểm tra fit chỉ nhận Train, binary/multiclass, imbalance, Validation thiếu lớp, probability alignment và metadata.

## Synthetic Validation

Cùng seed 42, 144 Train và 60 Validation, 5 features, class order 0/1/2, Normal synthetic_class_0. Fixture overlap nén khoảng cách giữa các lớp và thêm noise xác định bằng seed riêng từng split. Confusion matrix dùng hàng true, cột predicted. AUC/AP trung bình trên ba lớp đủ điều kiện. Latency là một batch predict, ms, biến động theo lượt. Artifact size là null vì không lưu model.

| Fixture | Model | Accuracy | Macro F1 | Weighted F1 | FPR | ROC-AUC | AP | Smoke ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| separated | random_forest | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 1.0000 | 1.0000 | 3.0078 |
| separated | xgboost | 0.9833 | 0.9677 | 0.9830 | 0.0000 | 1.0000 | 1.0000 | 1.4473 |
| overlap | random_forest | 0.6667 | 0.5755 | 0.6490 | 0.1389 | 0.8269 | 0.6465 | 4.5682 |
| overlap | xgboost | 0.7000 | 0.6209 | 0.6927 | 0.1389 | 0.8254 | 0.6488 | 1.3447 |

- separated, random_forest: matrix `[[36,0,0],[0,16,0],[0,0,8]]`. Precision/Recall/F1/Support theo thứ tự lớp: 1.0000/1.0000/1.0000/36, 1.0000/1.0000/1.0000/16, 1.0000/1.0000/1.0000/8.
- separated, xgboost: matrix `[[36,0,0],[0,16,0],[0,1,7]]`. Precision/Recall/F1/Support theo thứ tự lớp: 1.0000/1.0000/1.0000/36, 0.9412/1.0000/0.9697/16, 1.0000/0.8750/0.9333/8.
- overlap, random_forest: matrix `[[31,5,0],[9,4,3],[0,3,5]]`. Precision/Recall/F1/Support theo thứ tự lớp: 0.7750/0.8611/0.8158/36, 0.3333/0.2500/0.2857/16, 0.6250/0.6250/0.6250/8.
- overlap, xgboost: matrix `[[31,5,0],[7,6,3],[0,3,5]]`. Precision/Recall/F1/Support theo thứ tự lớp: 0.8158/0.8611/0.8378/36, 0.4286/0.3750/0.4000/16, 0.6250/0.6250/0.6250/8.

Dữ liệu được sinh để kiểm tra giao diện và quy ước metric. Số đo này chỉ mô tả hai fixture. Trước AWID3 cần thống nhất loader/cleaning cho invalid numeric, bộ chuyển ID nguồn sang nhãn canonical, feature order sau transform, split manifest và bằng chứng fit preprocessing trên Train. G0/S0/G1/G2 và nghiệm thu AI-05/06 vẫn thuộc quy trình nhóm.
