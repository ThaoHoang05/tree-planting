# Việc còn lại và điều kiện nghiệm thu

[Quay về tổng quan](README.md) · [Các bước chạy và test](chay_va_kiem_thu.md)

## P0 • Trước khi nối nguồn bơm

- [ ] **Rà soát bí mật trước khi push.** `backend/.env.example` có chú thích chứa thông tin đăng nhập thử. Xóa thông tin đó khỏi bản chuẩn bị chia sẻ và đổi mật khẩu nếu tài khoản tồn tại. Kiểm tra `git status -uall` và `git diff --cached`, không đưa `.env`, `secrets.h`, `mqtt_local.h`, `mqtt/private/` hoặc token vào Git.
- [ ] **Xác nhận quyền truy cập.** Đăng nhập bằng người dùng Supabase Auth có UID trong danh sách. Kiểm tra người hợp lệ đọc được cấu hình, người ngoài danh sách bị từ chối 403.
- [ ] **Chạy đủ kiểm thử.** Dùng PostgreSQL thử riêng để có 4 bài backend qua, không có bài bị bỏ qua. Chạy thêm `mqtt/test_flow.py`.
- [ ] **Nối mạch qua LAN.** Nạp firmware, kiểm tra TLS, đồng bộ giờ, `online=true` và hai bản ghi cảm biến cách nhau khoảng 5 phút. Xác nhận trạng thái đổi khi rút mạng và khôi phục sau khi nối lại.
- [ ] **Thử điều khiển khi đã ngắt nguồn bơm.** Kiểm tra chân relay, ACK, thời gian tắt, giới hạn 15 giây, nghỉ ngấm và ngăn lệnh bật trùng hoặc hết hạn. Xác nhận từng lịch chỉ chạy một lần trong phút đã đặt.
- [ ] **Rà soát đường điều khiển Serial.** Kiểm tra lệnh `on` khi cảm biến lỗi và trong thời gian nghỉ. Lệnh này hiện gọi trực tiếp `setPump`, cần áp dụng cùng điều kiện bảo vệ trước khi cấp điện cho bơm.

## P1 • Demo hệ thống thật

- [ ] **Phần cứng.** Kiểm tra nguồn riêng cho bơm, chống nhiễu, dây relay và độ ổn định khi đóng cắt. Lắp cảm biến mực nước và mưa, gửi dữ liệu thật, chặn bơm tại ESP32 khi cạn bồn kể cả khi mất mạng. Hiện thiếu cảm biến mực nước vẫn có thể bật bơm.
- [ ] **Hiệu chuẩn.** Chốt cây và loại đất demo. Đo lại giá trị đất khô, ướt và tốc độ bơm theo ml/giây. Lưu điều kiện đo, số lần lặp và kết quả. Ngưỡng 35% và 60% hiện chỉ là giá trị khởi đầu.
- [ ] **Thử có nước dưới giám sát.** Bố trí phương án ngắt điện, đo thời gian và thể tích thực, đối chiếu nhật ký. Xác nhận không reset ESP32 khi đóng cắt.
- [ ] **Frontend.** Hoàn thành đăng nhập, hiển thị online và thời điểm đo, biểu đồ lịch sử, điều khiển manual, auto và lịch. Hiển thị riêng lệnh đang chờ, lệnh bị từ chối và trạng thái mạch.
- [ ] **Vận hành.** Kiểm tra Open-Meteo với tọa độ vườn, xử lý mất Internet, đặt thời hạn lưu lịch sử và quy trình sao lưu. Nếu cần dùng khác mạng, thiết kế truy cập từ xa có TLS và phân quyền.

## P2 • AI và báo cáo

| Mục tiêu | Nguồn tham khảo | Việc cần chứng minh |
| --- | --- | --- |
| AI 1 • Dự đoán nhu cầu tưới | [Lúa tại Indonesia](https://data.mendeley.com/datasets/6tgywdm28j/1) | Xác nhận nhãn tưới. Nếu chỉ có bật/tắt, chưa thể suy ra lượng nước theo ml. |
| AI 2 • Phát hiện bất thường | [Khoai môn và hoa nhài tại Malaysia](https://data.mendeley.com/datasets/8h6s8y3gz2/1) | Thu mẫu cảm biến lỗi và bơm chạy nhưng đất không ẩm lên. Đo tỷ lệ báo sai. |
| AI 3 • Tưới theo giai đoạn sinh trưởng | [Lúa tại Indonesia](https://data.mendeley.com/datasets/6tgywdm28j/1) | Kiểm tra trường tuổi cây và giai đoạn, bổ sung hồ sơ cây, so sánh với ngưỡng cố định trên cây demo. |

- [ ] Tách dữ liệu huấn luyện và kiểm tra theo thời gian, kiểm chứng trên mô hình của nhóm trước khi mở chế độ AI. Hiện API chỉ khuyến nghị theo ngưỡng và từ chối bật AI.
- [ ] Hoàn thiện sơ đồ dây, ảnh mô hình, báo cáo, slide và lịch demo. Đối chiếu lại mốc nộp với giảng viên.

## Mẫu ghi kết quả

| Ngày | Người thử | Phiên bản Git và thiết bị | Ca thử | Mong đợi | Thực tế và bằng chứng | Đạt / lỗi |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

Lưu ảnh đã che thông tin đăng nhập. Khi một mục đạt, đánh dấu hoàn thành và ghi lại kết quả để người khác có thể kiểm tra lại.
