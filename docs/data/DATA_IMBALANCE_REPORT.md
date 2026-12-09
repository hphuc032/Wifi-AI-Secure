# DATA-08 Mất cân bằng lớp trên AWID3 Feature Fusion

Bản đo dùng mapping Zenodo v1 v1.0, mã nhãn nguyên bản 0–13 và
số block theo từng PKL. Số lượt dòng bằng số block nhân độ dài block.
Mỗi cửa sổ là một lượt xuất hiện, và các cửa sổ chồng nhau. Báo cáo
không gộp các view thành một ước lượng phân bố độc lập.

| Hàng/block | File PKL | Block | Lượt dòng | Đa số mã 0 | Thiểu số mã 4 | Tỷ số đa số/thiểu số |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 13 | 85.427 | 4.271.350 | 36.169 | 72 | 502,35 |
| 100 | 13 | 42.707 | 4.270.700 | 17.549 | 36 | 487,47 |
| 200 | 13 | 21.347 | 4.269.400 | 8.562 | 18 | 475,67 |

Cả 14 lớp xuất hiện ở cả ba view. Các mã **2, 3, 4, 7 và 10** đều
chiếm dưới 1% ở từng view. Tỷ lệ mã 0 giảm từ 42,34% ở view 50
xuống 41,09% ở view 100 và 40,11% ở view 200. Tên lớp lấy từ mapping,
không suy đoán theo file hoặc phân bố số. JSON ghi số lượng, tỷ lệ,
lớp vắng, đa số, thiểu số và tỷ số trên từng file và từng view.

Capture/session gốc chưa xác minh, nên số group độc lập cho mỗi lớp
là null. Số file hoặc số block của một lớp không đủ để xác nhận lớp
đó có thể xuất hiện trong ba partition độc lập. Không áp dụng lấy mẫu
lại hoặc sinh dữ liệu tổng hợp trong lần audit.

Bằng chứng máy đọc ở
`data/processed/awid3_feature_fusion/class_imbalance_report.json`.
Xem [phương pháp tái lập và phạm vi xác minh](DATA08_COMPLETION_REPORT.md).
