# DATA-01 và DATA-02 trên gói PKL dẫn xuất từ AWID3

## Nguồn và toàn vẹn

Gói nghiên cứu *A Hybrid Feature Fusion Approach for Multiclass Wi-Fi
Intrusion Detection Using Classical Machine Learning* do Şevval Şolpan,
Hakan Gündüz, Kerem Küçük và Fatih Özyurt phát hành trên Zenodo ngày
21/10/2025, bản v1, giấy phép CC BY 4.0. ZIP địa phương có 51.182.313 byte
và MD5 `0b29e1afa48100e65003da3df3780eb1`, khớp bản công bố. SHA-256 của ZIP là
`de2093ff84968a64824a3e04fbfc3bbbdea91bef87bbf2f62f1de333d47a4f0f`.
Đây là gói nghiên cứu đã tiền xử lý từ AWID3. G1 cho gói CSV chính thức của
University of the Aegean cần bằng chứng kiểm kê riêng.
[Zenodo v1](https://zenodo.org/records/17406710) ·
[Bài báo, mục 3.2 và Data Availability](https://link.springer.com/article/10.1007/s10207-026-01224-2)

`INFO.pdf` có một trang, xác nhận nguồn AWID3 và liệt kê số lượng block
theo 13 thư mục capture gốc. Tài liệu này cung cấp tên nhóm capture.
Bài báo bổ sung quy tắc gán nhãn block, với mã 0 cho block chỉ chứa lưu
lượng bình thường và mã 1–13 theo thứ tự nhóm capture trong bài.

## Kiểm kê trực tiếp

ZIP chứa 40 tệp, gồm 39 PKL và một PDF, tổng cộng 1.871.292.682 byte sau
giải nén. Tất cả PKL được đọc bằng bộ phân tích opcode protocol 4 có giới
hạn kích thước và số phần tử. Bộ đọc diễn giải ký hiệu NumPy và scalar
số, không gọi reducer. Dữ liệu nguồn nằm cạnh repository.

| Hàng/block | Tệp PKL | Số block | Số dòng trong block | Byte PKL |
| ---: | ---: | ---: | ---: | ---: |
| 50 | 13 | 85.427 | 4.271.350 | 623.849.903 |
| 100 | 13 | 42.707 | 4.270.700 | 623.754.977 |
| 200 | 13 | 21.347 | 4.269.400 | 623.565.096 |

Kiểm tra CRC của ZIP đạt và SHA-256 của từng thành viên khớp bản giải nén.
Mỗi PKL khai báo `numpy.ndarray` kiểu `object` với dạng
`(số block, số dòng/block, 17)`. JSON inventory ghi kích thước, SHA-256,
đường dẫn tương đối, kiểu scalar quan sát được và ước tính bộ nhớ cho từng
tệp. Số block của cả 39 PKL khớp từng dòng capture tương ứng trong
`INFO.pdf`. Số dòng là lượt xuất hiện
trong các cửa sổ. Bài báo mô tả bước trượt bằng nửa chiều dài block nên
các dòng trong cùng cấu hình cũng có thể xuất hiện nhiều lần.

## Vị trí nhãn và cách đọc báo cáo

PKL chứa giá trị theo vị trí. `axis_16` là tên trong báo cáo cho vị trí 17,
truyền bằng `--label-axis 16`. Việc đối chiếu dùng quy tắc mã trong bài báo,
kiểu scalar và tính nhất quán của giá trị trong từng block. Các tên
`axis_00` đến `axis_15` dùng để bảo toàn thứ tự 16 feature. Cần một đối
chiếu ở cấp cột để gắn tên Wireshark cho từng vị trí.

Số block theo mã gốc như sau. Các tỷ lệ phần trăm cho từng nhóm nằm trong
`label.class_percent_by_sequence` của JSON.

| Mã PKL | Tên trong bài báo | 50 hàng | 100 hàng | 200 hàng |
| ---: | --- | ---: | ---: | ---: |
| 0 | Normal | 36.169 | 17.549 | 8.562 |
| 1 | Deauthentication | 2.484 | 1.242 | 621 |
| 2 | Disassociation | 432 | 217 | 109 |
| 3 | Reassociation | 351 | 176 | 88 |
| 4 | Rogue access point | 72 | 36 | 18 |
| 5 | KRACK | 2.276 | 1.141 | 571 |
| 6 | Kr00k | 10.887 | 5.448 | 2.728 |
| 7 | SSH brute force | 740 | 376 | 189 |
| 8 | Botnet | 4.268 | 2.152 | 1.087 |
| 9 | Malware | 5.886 | 3.035 | 1.564 |
| 10 | SQL injection | 146 | 73 | 37 |
| 11 | SSDP amplification | 5.986 | 2.998 | 1.504 |
| 12 | Evil twin | 7.553 | 4.129 | 2.161 |
| 13 | Website spoofing | 8.177 | 4.135 | 2.108 |

Cả ba nhóm có 14 lớp và không thiếu nhãn. Mã 0 phổ biến nhất, mã 4 ít
nhất. Tỷ số lớp lớn nhất so với nhỏ nhất lần lượt là 502,35, 487,47
và 475,67 ở nhóm 50, 100 và 200.
[Quy tắc mã và tên lớp của tác giả, mục 3.2](https://link.springer.com/article/10.1007/s10207-026-01224-2)

## Chất lượng và trùng lặp

Số liệu `quality_report.json` đo từng vị trí, gồm missing, vô cực, số giá
trị phân biệt, thống kê số hữu hạn và cờ chất lượng. Cờ gần hằng dùng ngưỡng
99% giá trị hiện diện. Cờ cardinality cao yêu cầu ít nhất 50 giá trị
phân biệt và tỷ lệ phân biệt từ 95%. Kiểm tra trùng chính xác dùng SHA-256
trên giá trị float64 theo thứ tự cột. Phép so sánh gần trùng dùng các dòng
giống 16 giá trị feature và khác giá trị cuối.

| Hàng/block | Dòng dư trong từng tệp | Lượt dòng có bản trùng ở tệp khác cùng nhóm | Lượt dòng có bản trùng ở nhóm khác |
| ---: | ---: | ---: | ---: |
| 50 | 4.079.768 | 7.841 | 4.268.806 |
| 100 | 4.079.272 | 7.339 | 4.270.697 |
| 200 | 4.078.120 | 7.038 | 4.267.427 |

Có 12.237.160 lượt dòng dư khi đếm riêng trong từng tệp PKL. Các cột
trùng giữa tệp và giữa nhóm đếm lượt dòng có ít nhất một bản khớp, nên
có thể chồng lên cột dòng dư. Không tệp nào có SHA-256 giống nhau.
Có 7.326.790 lượt dòng thuộc 29.508 bộ giá trị feature xuất hiện với
nhiều nhãn block. Khớp giá trị trên dữ liệu chuẩn hóa không đủ để truy
nguyên từng frame hoặc thời điểm capture.

So sánh từng cặp theo số lần xuất hiện tối thiểu của mỗi hash cho kết
quả 4.217.310 dòng khớp ở cặp 50/100, 4.174.515 ở cặp 50/200 và
4.227.733 ở cặp 100/200. Mỗi cặp khớp hơn 97% theo quy mô nhóm nhỏ hơn.
Kết quả phù hợp với việc tái phân đoạn cùng nguồn AWID3 ở các độ dài
khác nhau. Các nhóm vẫn có phần dư riêng và được giữ độc lập trong báo cáo.

- **Schema và giá trị.** Cả ba nhóm có 16 cột kiểu float và một cột
  nhãn integer. Không có missing, vô cực, cột hằng hoặc cờ cardinality cao.
  Bốn trục gần hằng trong cả ba nhóm là `axis_06`, `axis_11`,
  `axis_13` và `axis_14`. Đây là các cột cần xem xét khi đánh giá
  feature. Chưa có căn cứ từ tên cột để kết luận cột nào là định danh.
- **Classification.** Gói phù hợp thử nghiệm phân loại ở cấp block,
  với 14 nhãn có phân bố đo được. Mức mất cân bằng và độ trùng cao làm
  cho việc chia ngẫu nhiên theo dòng hoặc block kề nhau có nguy cơ rò rỉ.
  Cần split theo provenance capture và kiểm tra trùng xuyên split.
- **Anomaly detection.** Có thể dựng baseline cấp block từ các block mã 0,
  chiếm khoảng 40–42% mỗi nhóm. Nhãn được gán cho cả block, nên số liệu
  hiện tại chưa đủ đánh giá phát hiện bất thường ở cấp frame. Đánh giá
  tổng quát hóa còn cần dữ liệu tách biệt theo capture hoặc môi trường.

## Kiểm thử và tích hợp

Bộ fixture nhỏ kiểm tra PKL lỗi, checksum, shape, missing, phân bố lớp,
trùng lặp, sai khác schema, tái lập JSON và đường chạy từ adapter PKL qua
`FeatureSchema`, `clean_batch` đến `DataPreprocessor`. Bộ kiểm thử
`tests/data` có 70 bài đạt trên Python 3.14.2. `compileall src/data` và
`git diff --check` đạt. Python 3.11 không có trong danh sách Python cài đặt.
Thử tích hợp trên block đầu tiên của `200_4_attack.pkl` cho 200 dòng,
16 feature theo thứ tự, nhãn tách riêng và provenance block. Lần chạy
này kiểm tra đường dữ liệu, chưa đánh giá mô hình.

Các file báo cáo nằm trong `data/processed/awid3_feature_fusion/`.
Xem [lệnh tái lập](../../src/data/README.md) và [bàn giao](DATA_HANDOFF_TO_AI.md).

Các phép đo bổ sung dùng cùng bản phát hành được trình bày trong
[Feature Mapping](FEATURE_MAPPING_REPORT.md) và [Capture Provenance](CAPTURE_PROVENANCE_REPORT.md).

[DATA-07](PREPROCESSING_PIPELINE_REPORT.md) kiểm tra transform trên block
50, 100 và 200 hàng với state thử nghiệm fit trên một block 50 hàng.
Phép thử kiểm tra API và giữ nguyên kết quả DATA-01/02. G2 vẫn chờ DATA-06.
