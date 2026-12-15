# DATA-12 Raw-to-processed pipeline

DATA-12 điều phối inventory, profile, kiểm tra schema, loader, cleaning
và transform từ state đã fit. CSV dùng thư viện chuẩn và SQLite. PKL
dùng bộ đọc opcode hiện có và NumPy cho profile. Pipeline không tạo
split hoặc fit state.

## Cấu hình và lệnh

Sao chép [config mẫu](../../configs/data/pipeline.example.json), thay
đường dẫn và định danh bằng bản phát hành đang kiểm tra. Đường dẫn
trong JSON tính từ thư mục config. Đường dẫn CLI tính từ thư mục
hiện hành. Chọn một thư mục nguồn và một đích mới nằm ngoài nguồn.
Thư mục cha của đích phải tồn tại.

```powershell
python -m src.data.cli pipeline --config configs/data/pipeline.example.json --dry-run
python -m src.data.cli pipeline --config configs/data/pipeline.example.json --output-dir <new-output-dir> --chunk-size 4096 --verbose
```

Dry run kiểm tra config và đường dẫn thư mục, chưa quét nguồn hoặc
xác minh nội dung artifact. `inventory` và `profile` vẫn chạy như cũ.

| Trường | Cách dùng |
| --- | --- |
| `dataset` | Bắt buộc khai báo source, version, format và root. Có thể khai báo encoding và label_column đối với CSV. Với PKL khai báo label_axis theo mapping. |
| `schema` | `path` là FeatureSchema tường minh cho transform. PKL và mode official cần thêm `mapping_path` và `mapping_sha256`. |
| `processing` | `mode` là inspect, experimental hoặc official. Khai báo chunk_size và invalid_numeric (error hoặc report). Có thể khai báo missing_tokens và strip_categories. |
| `preprocessing` | Transform cần state_path và expected_sha256. Có thể khai báo model_feature_names để đối chiếu metadata model. Nếu bỏ trống thì dùng thứ tự output đã lưu trong state. Official cần split_manifest. |
| `output` | Định dạng jsonl, đích phải là thư mục mới. |

- `inspect` chỉ tạo inventory và profile, hữu ích khi chưa có schema.
- `experimental` transform với schema, checksum và state được cung
  cấp. JSONL và manifest giữ execution mode và fit scope của state.
  Với Zenodo v1, đặt source theo DOI trong mapping, version
  `zenodo_v1`, format `pkl`, label_axis `16` và chọn một độ dài block.
  Có thể lưu schema tường minh bằng `FeatureMapping.load(path).to_schema().save(schema_path)`.
  Dùng state `preprocessing_state.experimental.json` cho chạy kỹ thuật.
- `official` thêm điều kiện schema đã xác minh, manifest DATA-06 PASS
  và state Train-only khớp checksum, số hàng Train và fingerprint Train.
  Zenodo v1 hiện chưa thỏa điều kiện này. Schema vị trí của Zenodo
  không được dùng làm schema của AWID3 CSV gốc.

## Artifact và tính tái lập

| Tệp | Nội dung |
| --- | --- |
| `inventory.json`, `profile.json` | SHA-256 nguồn, schema quan sát, số hàng, nhãn, thiếu/sai kiểu, lỗi và trùng lặp. |
| `processed.jsonl` | Dòng đầu khai báo thứ tự feature, label mapping, phiên bản schema/mapping/state và mode. Mỗi dòng tiếp theo có `x`, `y`, `raw_label`, provenance nguồn tương đối, tọa độ dòng và block nếu có. |
| `quality_report.json` | Bộ đếm cleaning, imputation, missing/NaN/invalid, category lạ và duplicate excess theo profile. Cờ chất lượng cột thô nằm ở profile. Duplicate được giữ. |
| `pipeline_manifest.json` | Định danh dataset/config/schema/mapping/state, SHA-256 nguồn, số hàng, trạng thái theo bước và file, SHA-256 từng artifact dữ liệu và fingerprint tổng. |
| `run.json` | Timestamp UTC, phiên bản Python/NumPy và pipeline. Tệp này tách khỏi fingerprint ổn định. |

JSON dùng UTF-8, LF, key sắp xếp, không chấp nhận NaN/vô cực ở output.
SHA-256 artifact tính trên byte. Fingerprint manifest tính trên JSON
chuẩn trước khi thêm chính fingerprint. Vị trí config, nguồn và output
không nằm trong fingerprint cấu hình. Thay đổi chunk size đổi fingerprint
cấu hình và manifest, còn byte của các artifact dữ liệu phải trùng.
CSV đọc theo lô. Profile PKL ghi mảng tạm xuống đĩa, giữ một PKL đã
giải mã hoặc một vector cột của nhóm khi tính thống kê chính xác.
Loader PKL vẫn giải mã một tệp mỗi lần trong giới hạn sẵn có.

Pipeline sao chép nguồn vào snapshot tạm cùng ổ đĩa với đích. Inventory,
profile và loader dùng chung snapshot này. Cần đủ dung lượng cho bản sao
nguồn, file tạm của profile và output. Snapshot được dọn sau lần chạy.
Output được dựng trong thư mục staging cùng ổ đĩa. Khi hoàn tất,
pipeline đối chiếu số hàng, kiểm tra lại nguồn và artifact, ghi hash,
đóng tệp và đổi tên thư mục staging. Khóa cạnh đích ngăn hai lần chạy
pipeline cùng xuất vào một nơi. BLOCKED và FAILED giữ bằng chứng đã
hoàn thành cùng bước lỗi, không xuất ma trận từng phần. Số hàng bị
từ chối gồm hàng malformed đã đếm hoặc hàng đầu tiên làm dừng
loader PKL, cleaning hay transform. Hàng PKL lỗi nhãn được tính cả khi
batch đang đệm chưa được yield. Lỗi trước staging hoặc lỗi xuất bản không tạo
thư mục kết quả. Sau khi sửa lỗi, dùng đích mới.

Mã thoát là 0 cho SUCCESS/INSPECTED, 1 cho lỗi xử lý, 2 cho config
hoặc lỗi xuất bản, 3 cho BLOCKED.

## Kiểm thử và giới hạn

```powershell
python -m pytest tests/data -q
python -m compileall -q src/data tests/data
python -m pip check
git diff --check
```

Bật `WIFI_ZENODO_ROOT` cho smoke test PKL. Test DATA-12 bao gồm fixture
CSV/PKL, đổi vị trí output, so khớp byte ở chunk 1/16/256/1024, thay đổi
nguồn/schema/nhãn/state, lỗi ở batch sau và lỗi công bố artifact.
Toàn bộ suite có 244 test đạt, 0 bỏ qua trên cả Python 3.11.18 và 3.14.2,
gồm regression khi nguồn đổi rồi khôi phục và khi PKL lỗi nhãn trước
khi loader yield batch.
Các lệnh compileall, pip check và git diff --check đạt trên cả hai.

Đã chạy hai lần mỗi tệp Zenodo thật `50_4_attack.pkl`,
`100_4_attack.pkl` và `200_4_attack.pkl` với chunk 256 và 1.024. Các
lần chạy tương ứng xuất 5.950, 5.900 và 5.800 dòng, đều giữ
`EXPERIMENTAL` và checksum artifact giống nhau trong từng cặp.

| Hàng/block | SHA-256 của processed.jsonl |
| ---: | --- |
| 50 | `068ebaf5272499d6a435088dacb18404f3e71d9914af047e9f3d4e00b35ff5a8` |
| 100 | `b7af5630a2ac61938ce38c4b27c7d9ef76f233bd7a8e72477cc1a69812c76216` |
| 200 | `f8a7c2cb698b9cc429dc0128b0cb3e5316db9f5cc1e17fa386be868f2ec96abe` |

Đây là mẫu kỹ thuật ba tệp, chưa chạy toàn bộ 39 PKL qua DATA-12. Workspace
không có AWID3 CSV gốc để kiểm chứng số tệp, bản ghi hoặc lỗi ZIP được
báo cáo. G1 còn thiếu schema gốc đã xác minh, G2 còn thiếu lineage và
split đã audit. DATA-12 không xác nhận G1/G2/G3/G4.
