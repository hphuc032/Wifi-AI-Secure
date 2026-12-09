# DATA-06 Chiến lược chia Train / Validation / Test

DATA-06 dùng kiểm tra tối thiểu để thông qua split. Phân tích sâu về mất
cân bằng và trùng lặp vẫn thuộc DATA-08 theo Master Plan.

## Grouping và gán tập

`DatasetSplitter(FeatureMapping, SplitConfig)` nhận `SplitBlock` gồm
`BlockProvenance`, mảng hàng theo thứ tự vật lý và SHA-256 file nếu có.
Mặc định ratios 70/15/15 và seed 42. Chỉ số block từ 0, nhận diện bởi
đường dẫn PKL tương đối và chỉ số trong file. Nhãn nguyên gốc lấy từ
cột khai báo trong mapping. Dùng `block_sizes=(50,)` để chọn một view.
Đầu vào nhiều độ dài cần khai báo rõ toàn bộ view được chọn.

| Chiến lược | Hành vi |
| --- | --- |
| Capture | Ưu tiên khi mỗi block có capture ID cùng bằng chứng VERIFIED. |
| Session | Dùng khi lineage session được xác minh và đơn vị này phù hợp với đánh giá độc lập. Session có thể bao gồm nhiều capture. |
| Source sequence | Dùng khi lineage nguồn chuỗi được xác minh. Đơn vị đánh giá là chuỗi nguồn đã xác minh. |
| Overlap component | Cohort khảo sát từ cạnh có bằng chứng do phép đo cung cấp. Mỗi block phải được phủ bởi cạnh. Kết quả vẫn BLOCKED cho split chính thức. |
| Unknown | Không lập các partition. Cần bằng chứng lineage trước khi chạy chính thức. |

Group được tổ hợp theo các ID đã xác minh và các cạnh overlap đã biết.
Connected component là đơn vị gán. Các khóa ổn định được sắp xếp trước
khi dùng seed. Thuật toán tham lam ưu tiên nhóm có lớp hiếm, rồi tối ưu
sai lệch kích thước và phân bố lớp. Báo cáo ghi requested/actual ratio,
sai lệch, số group, tỷ lệ từng lớp và lớp vắng. Lớp xuất hiện trong dưới
ba group không thể xuất hiện đủ cả ba partition bằng split nguyên group.

## Audit và manifest

Audit dùng lại chỉ mục SQLite của `leakage_audit` để rà block ID, SHA-256
hàng nguyên bản, chuỗi chính xác, chuỗi feature, đoạn liên tục giống nhau,
group vượt tập, nhãn xung đột và khớp xuyên độ dài. Ngưỡng overlap mặc định
25 hàng. Cạnh overlap đã biết được kiểm tra trực tiếp. Trùng giá trị
chuẩn hóa có thể khiến đề xuất bị bác bỏ dù capture ID khác nhau. Nếu
một view duy nhất được chọn, kiểm tra xuyên cấu hình là NOT_APPLICABLE.

Manifest JSON không chứa ma trận. Manifest lưu checksum block, checksum
file nếu có, provenance, label, config, tỷ lệ và kết quả audit. Fingerprint
dataset của engine bao gồm block, mapping và provenance. SHA-256 của
manifest bao gồm nội dung quyết định và tham chiếu state, với timestamp
tạo lưu riêng. `save_manifest` và `load_manifest` kiểm tra checksum.
`DatasetSplitter.validate` ghép lại dữ liệu và chạy lại audit trước fit.

## Quy trình chính thức khi có lineage

```python
from src.data.feature_mapping import FeatureMapping
from src.data.splitter import DatasetSplitter, SplitConfig, save_manifest
from src.data.split_preprocessing import fit_train_state

mapping = FeatureMapping.load(mapping_path)
engine = DatasetSplitter(mapping, SplitConfig(block_sizes=(50,), strategy="capture"))
# verified_blocks là SplitBlock có lineage gốc đã xác minh.
proposal = engine.split(verified_blocks, known_overlaps=measured_edges)
save_manifest(proposal, manifest_path)
if proposal["split_status"] == "PASS":
    fit_train_state(engine, manifest_path, verified_blocks, official_state_path)
```

`fit_train_state` xác minh lại manifest và audit, chỉ fit các hàng thuộc
Train, rồi ghi SHA-256 state cùng fingerprint input Train. State và
manifest đặt cùng thư mục. Validation và Test chỉ transform. Khi
`split_status` là BLOCKED hoặc REJECTED, API từ chối fit chính thức.
