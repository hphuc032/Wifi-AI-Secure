# WiFi-AI Secure P2D | Windows x64 · Experimental MVP

Chạy WiFi-AI Secure P2D 0.2.0 Setup.exe, chọn cài đặt và mở ứng dụng. Lần sau nhấn biểu tượng P2D trên Desktop hoặc trong Start. Không cần cài Python, pip hoặc đăng nhập. Yêu cầu Windows 10/11 x64, .NET Framework 4.8, trình duyệt hiện đại và thư viện Microsoft Visual C++ x64 cho các gói native. Dành khoảng 2 GB dung lượng trống. Bộ cài thử nghiệm chưa ký số. Đối chiếu SHA-256 trước khi chạy.

Cửa sổ P2D quản lý dịch vụ. Đợi trình duyệt mở địa chỉ 127.0.0.1 với cổng riêng. Nếu đóng tab, nhấn Mở Dashboard. Đóng cửa sổ P2D để dừng dịch vụ. Đừng đóng cưỡng bức khi đang ghi dữ liệu. Nếu ứng dụng đang chạy, mở cửa sổ trên thanh tác vụ.

## Dashboard v0.2.0

Giao diện tối từ PR #45. Ở Tổng quan, nhập nhãn chính xác rồi nhấn Enter để lọc lịch sử. Biểu đồ cảnh báo phân loại tối đa 10 sự kiện gần nhất. KPI tính trên toàn bộ dữ liệu đã lưu của phiên. Non-alert không đồng nghĩa với an toàn.

## Các chế độ

- Dashboard dùng SQLite riêng. Lần đầu dữ liệu đã lưu có thể trống. Chọn MOCK / DEMO ở Tổng quan để xem mẫu. Các trang và giới hạn giống bản web. CSV Offline kiểm tra demo_count và demo_signal. Model Evaluation giữ trạng thái như bản web.
- Chỉ với quyền sử dụng bộ tham chiếu AWID3, chọn Binary hoặc Multiclass, nhấn Chạy chế độ đã chọn và chọn awid3-xgb-app-private.zip nguyên bản. Gói này không đi kèm bộ cài. Không chọn gói Wave 2. Xác minh không đạt thì dừng, không thay bằng dữ liệu mẫu.
- Phiên hợp lệ tự chạy Raw và Prepared trên cùng bộ Validation tham chiếu trước khi mở Dashboard. Đó là hai lượt trên cùng dữ liệu. Chỉ dùng một tác vụ mỗi phiên. Thay đổi chế độ dừng phiên trước. Nếu xảy ra lỗi, kiểm tra gói và chọn lại Dashboard.
- Không giám sát WiFi trực tiếp, không bật suy luận chính thức. Chỉ dùng máy cá nhân được phép. Không chia sẻ cổng hoặc chuyển tiếp mạng.

## CSV mới trên máy · EXPERIMENTAL

Chọn Binary hoặc Multiclass và mở ZIP gốc. Sau lượt tham chiếu, vào CSV Offline, tải mẫu tiêu đề, thêm các dòng dữ liệu rồi chọn Dự đoán offline. CSV UTF-8, dấu phẩy, tối đa 1 MiB và 10.000 dòng dữ liệu. Chỉ nhận số nguyên theo đúng thứ tự sau.

`frame.len,wlan.duration,wlan.fc.type,wlan.fc.subtype,wlan.fc.frag,wlan.fc.moredata,wlan.fc.protected,wlan.fc.pwrmgt,wlan.fc.retry`

Miền lần lượt là 1–4294967295, 0–65535, 0–3, 0–15 và năm cờ 0 hoặc 1. Chỉ dùng dữ liệu được phép và có cùng ngữ nghĩa AWID3. Kiểm tra định dạng không xác nhận nguồn đo. Không nhận PCAP, nhãn, MAC hoặc Prepared. Tệp sai bị từ chối toàn bộ. Không huấn luyện lại.

Kết quả tạm trong trang CSV, tách khỏi SQLite và replay. Tải kết quả trước khi đổi trang. Mỗi dòng kết quả có số thứ tự, tác vụ, nhãn, xác suất của nhãn và cờ cảnh báo. Chưa đánh giá độ chính xác trên nguồn mới.

## Dữ liệu và gỡ cài đặt

Chương trình nằm tại %LOCALAPPDATA%\Programs\WiFi-AI Secure P2D. Dữ liệu Dashboard ở %LOCALAPPDATA%\WiFi-AI Secure P2D\Data\events.sqlite3, tách biệt với bản web. Thư mục session tạm của phiên AWID3 chứa dữ liệu riêng trong lúc chạy. P2D dọn thư mục khi đóng bình thường. Sau sự cố mất điện, kiểm tra dữ liệu tạm còn sót với người quản lý trước khi chia sẻ máy. Không đưa thư mục Data vào Git.

Đóng P2D rồi gỡ bằng Settings > Apps. Bản gỡ giữ dữ liệu Dashboard của người dùng. Muốn cài lại hãy gỡ bản cũ trước. Bản web gốc vẫn dùng được riêng.
