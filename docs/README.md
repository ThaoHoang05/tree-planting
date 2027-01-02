# Hệ thống tưới cây thông minh • Bàn giao ngày 30/12/2026

**Nhánh làm việc** `backend`. Muốn chạy trên laptop, bắt đầu với [hướng dẫn chạy và kiểm thử](chay_va_kiem_thu.md). Khi có ESP32, ưu tiên [kiểm chứng trên mạch thật](viec_con_lai.md). Frontend và backend xem [luồng thiết lập và thông số cho người dùng config](thong_so_nguoi_dung.md).

## Những gì đã thay đổi

Dự án ban đầu điều khiển bơm bằng cảm biến đất và lệnh Serial. Bản hiện tại bổ sung đường truyền hai chiều qua Mosquitto và FastAPI. Nhóm chuyển kế hoạch lưu trữ từ Firebase sang PostgreSQL trên Supabase và thay nhận diện bệnh lá bằng tối ưu tưới theo giai đoạn sinh trưởng.

```text
Cảm biến → ESP32-S3 ⇄ Mosquitto ⇄ FastAPI ⇄ Supabase PostgreSQL
              ↓                      ├── Supabase Auth
           Relay → Bơm               ├── Open-Meteo
                                     └── Swagger / client HTTP
```

| Thành phần | Phần đã triển khai | Tệp chính |
| --- | --- | --- |
| Firmware | Giữ tự động và Serial. Thêm WiFi, NTP UTC+7, MQTT qua TLS, nhận cấu hình, lịch tưới và phản hồi lệnh. Khi thiếu header cấu hình, sketch vẫn chạy offline. | [Sketch](../firmware/watering_esp32/tree_watering_esp32/tree_watering_esp32.ino) · [MQTT](../firmware/watering_esp32/tree_watering_esp32/irrigation_mqtt.h) |
| Broker | Mosquitto cục bộ, hai tài khoản `api` và `board` có quyền theo topic. Chế độ LAN sinh chứng chỉ và header cho mạch. | [Khởi chạy](../mqtt/local.py) · [Thử 5 topic](../mqtt/test_flow.py) |
| API | Xác thực token và danh sách UID, xem cảm biến, gửi lệnh, cấu hình lịch, xem dự báo 3 ngày và khuyến nghị theo ngưỡng. | [FastAPI](../backend/main.py) · [Kiểm tra dữ liệu](../backend/models.py) |
| Lưu trữ | `irrigation.devices` giữ cấu hình và trạng thái, `readings` giữ số đo theo thiết bị và giây, `commands` lưu lệnh và phản hồi. | [SQL](../backend/schema.sql) · [Truy vấn](../backend/database.py) |
| Điều khiển | Gửi cấu hình có phiên bản qua topic giữ lại bản tin cuối. Lệnh bơm không giữ lại, có ID và hết hạn sau 10 giây. | [MQTT phía backend](../backend/mqtt_service.py) · [Định dạng bản tin](../backend/README.md) |

`init_db.json` là mẫu từ thiết kế cũ. Khi dựng Supabase dùng `backend/schema.sql`. Dashboard riêng và các mô hình học máy vẫn đang ở giai đoạn kế hoạch. Swagger là giao diện thử API hiện có.

## Cách đọc trạng thái

- `/health` báo `mqtt=true` khi **backend kết nối được broker**. Muốn biết ESP32 có hoạt động, kiểm tra `/api/status`. Thiết bị gửi trạng thái mỗi 10 giây và được xem là offline sau 30 giây không báo.
- ESP32 đọc cảm biến khoảng 2 giây một lần, gửi số đo đầu tiên sau khi kết nối rồi mỗi 5 phút. Trạng thái bơm mới nhất nằm ở `reported.pumpOn`.
- `queued=true` cho biết cấu hình được xếp gửi. So sánh `reported.revision` và `revision` để biết thiết bị đã áp dụng chưa.
- HTTP 202 cho biết backend đã xếp lệnh gửi. Đối chiếu `commandId` trong `/api/commands`, kiểm tra `result.accepted` và trạng thái từ mạch. Muốn xác nhận có nước chảy cần quan sát thực tế.

## Bằng chứng kiểm thử

| Phạm vi | Kết quả đã ghi nhận | Giới hạn |
| --- | --- | --- |
| Backend đang chạy | `/health` trả `{"database":"ok","mqtt":true}`. Gọi `/api/status` thiếu token trả 401. | Chưa xác nhận đăng nhập thành công bằng tài khoản thật trong lần kiểm tra này. |
| MQTT | Đã chạy lại đủ `config`, `telemetry`, `status`, `command`, `ack`. | Broker thử riêng, dữ liệu trong bộ nhớ, không kiểm tra TLS LAN. |
| Backend tự động | Lần trước 4/4 qua trên PostgreSQL thử. Lần kiểm tra tài liệu có 1 qua và 3 bỏ qua vì không đặt `TEST_DATABASE_URL`. | Auth và thiết bị được mô phỏng. Cần chạy lại đủ bộ sau thay đổi. |
| Firmware | Đã biên dịch cho ESP32-S3 với thông tin giả. | Chưa xác nhận nạp mạch, kết nối LAN hoặc vận hành bơm. |

Các kết quả trên ghi nhận tại thời điểm kiểm tra. Khi bàn giao máy khác, chạy lại [các bước kiểm thử](chay_va_kiem_thu.md) và cập nhật [danh sách công việc](viec_con_lai.md).
