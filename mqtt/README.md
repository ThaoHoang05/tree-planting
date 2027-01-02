# MQTT cho mô hình tưới cây

Chạy từ thư mục tree-planting. Dùng Mosquitto 2.x cài trên Windows và Python 3.11+. Không cần tài khoản cloud. Laptop phải chạy broker và backend trong lúc điều khiển.

## Chạy thử trên laptop

Terminal 1 (chỉ chạy nếu chưa có broker của project trên cổng 1883)

```powershell
python mqtt/local.py
```

Script dùng backend/.env đã cấu hình Supabase, tự tạo tài khoản api và board với quyền riêng cho 5 topic của DEVICE_ID. Chỉ các biến MQTT_* trong .env được cập nhật. Cổng 1883 chỉ lắng nghe 127.0.0.1. Không chạy hai bản local.py cùng lúc. Nhấn Ctrl+C để dừng.

Terminal 2

```powershell
backend\.venv\Scripts\python.exe -m uvicorn main:create_app --factory --app-dir backend --reload --reload-dir backend
```

Mở http://127.0.0.1:8000/health để xem database và mqtt. Khi mqtt=true, backend đã kết nối broker. GET /api/status trong Swagger cho biết ESP32 có gửi heartbeat hay chưa.

Kiểm thử bằng ESP32 giả lập, không đụng tới Supabase hay broker đang chạy

```powershell
backend\.venv\Scripts\python.exe mqtt/test_flow.py
```

## Kết nối ESP32 thật

1. Chọn cùng WiFi với laptop, dùng băng tần 2.4 GHz cho ESP32 và mạng có Internet để đồng bộ giờ NTP. Dùng ipconfig xem IPv4 của WiFi. Nên cố định IP này trên router.
2. Dừng broker laptop của project trước khi chạy lại với IP thật thay cho ví dụ sau. Nếu Python chưa có cryptography, chạy `python -m pip install cryptography`.

```powershell
python mqtt/local.py --lan 192.168.1.20
```

3. Broker vẫn phục vụ backend tại 127.0.0.1 và mở TLS cổng 8883 trên đúng IP LAN đã chọn. Nếu Windows Firewall hỏi, chỉ cho phép mạng riêng tin cậy. Không chuyển tiếp cổng trên router.
4. Trong firmware/watering_esp32/tree_watering_esp32, script tạo mqtt_local.h chứa tài khoản board và chứng chỉ. WiFi không nằm trong code: sau khi nạp, nối điện thoại vào mạng TuoiCay-XXXX để nhập, xem [hướng dẫn](../docs/thong_so_nguoi_dung.md). Không chia sẻ mqtt_local.h, backend/.env hay mqtt/private. Khi đổi IP, tạo lại header với --lan và nạp lại firmware. Chứng chỉ có hạn một năm.
5. Arduino IDE dùng ESP32S3 Dev Module, Arduino-ESP32 3.x, ArduinoJson 7, DHT sensor library, Adafruit Unified Sensor. Mở tree_watering_esp32.ino, ngắt nguồn cấp bơm rồi mới nạp. Thiếu mqtt_local.h, firmware chạy offline.
6. Kiểm tra /api/status sau khi NTP và MQTT kết nối. Xem /api/sensors/current sau lần đọc đầu tiên. Kiểm tra lệnh tắt trước khi cấp nguồn bơm. Khi mất kết nối, thiết bị có thể tự tưới lại theo ngưỡng cảm biến. Lệnh tắt tức thời không thay thế chế độ manual hay việc ngắt nguồn khi bảo trì.

Xem [quy ước bản tin và API](../backend/README.md). Tần suất status là 10 giây, telemetry là 5 phút. Dữ liệu và lịch dùng thời gian thực. Broker không lưu lịch sử qua lần khởi động lại, backend gửi lại cấu hình từ PostgreSQL khi kết nối.
