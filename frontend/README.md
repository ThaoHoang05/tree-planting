# Frontend — GreenFlow Dashboard

Giao diện web HTML/CSS/JS thuần (không cần bước build), tông xanh lá – trắng, kết nối trực tiếp với FastAPI backend và Supabase Auth.

## Tính năng chính
- **Đăng nhập**: Hỗ trợ Supabase Auth (email/mật khẩu), dán Access Token (từ `backend/login.py`), hoặc vào **Chế độ Demo** để xem thử giao diện với dữ liệu mô phỏng.
- **2 chế độ tưới (người dùng chọn)**:
  - **Tự động (`auto`)**: Tự bật/tắt bơm theo ngưỡng độ ẩm đất, chỉnh được ngưỡng bật/tắt, thời gian chạy tối đa (1–15s) và thời gian nghỉ ngấm (≥60s).
  - **Thủ công (`manual`)**: Bật/tắt bơm trực tiếp với thanh chọn thời lượng an toàn (1–15s), hiển thị cảnh báo bảo vệ từ backend/ESP32 và nhật ký xác nhận (ACK).
- **Thông số cảm biến**:
  - Nhiệt độ gần cây & độ ẩm không khí (DHT11)
  - Độ ẩm đất (với vạch ngưỡng bật/tắt & giá trị raw ADC)
  - Ánh sáng (%)
  - Mức nước bình tưới (có trạng thái Đủ nước / Cạn nước / Chưa lắp) & cảm biến mưa
- **Dự báo thời tiết**: Open-Meteo API (thời tiết hiện tại + dự báo 3 ngày gồm lượng mưa, xác suất mưa, ET0), chọn nhanh khu vực.
- **Biểu đồ lịch sử**: Canvas 2D thuần (không phụ thuộc CDN), xem độ ẩm đất, nhiệt độ/độ ẩm không khí và ánh sáng.

## Cách chạy nhanh trên Windows

Mở terminal tại thư mục gốc `tree-planting`:

```powershell
python -m http.server 5500 --directory frontend
```

Sau đó mở trình duyệt tại: `http://127.0.0.1:5500`

> Lưu ý: `http://127.0.0.1:5500` và `http://localhost:5500` khớp với cổng Live Server và `CORS_ORIGINS` thông dụng của backend. Khi đăng nhập bằng tài khoản Supabase thật, bấm **Cấu hình máy chủ API & Supabase** trên màn hình đăng nhập để nhập `API Base URL`, `Supabase URL` và `Supabase Publishable Key` (lưu cục bộ trên `localStorage`, **không** nhập `DATABASE_URL` hay mật khẩu MQTT).
