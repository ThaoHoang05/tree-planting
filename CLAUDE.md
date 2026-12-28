# CLAUDE.md — Hệ thống tưới cây công nghiệp thông minh

Project môn học của nhóm 3 người: mô hình tưới tự động cho cây công nghiệp (cà phê / hồ tiêu) dùng ESP32-S3, web dashboard tự làm và 3 tính năng AI. Hạn nộp dự kiến **25–26/12/2026** (chưa chốt với giảng viên).

Kế hoạch chi tiết: https://claude.ai/artifact/1ExnksNJ5cgjhiM5YweDzo

## Cấu trúc thư mục

```
tuoi-cay-thong-minh/
├── firmware/
│   ├── watering_esp32/          # chương trình chính (Arduino)
│   │   └── tree_watering_esp32/
│   │       ├── tree_watering_esp32.ino
│   │       ├── config.h         # chân GPIO, hiệu chuẩn, ngưỡng (dự kiến tách)
│   │       ├── cloud.h / .cpp   # MQTT (PubSubClient + ArduinoJson, buffer 512B)
│   │       └── secrets.h        # WiFi, tài khoản MQTT — KHÔNG commit
│   └── tests/                   # sketch thử từng phần, mỗi sketch 1 thư mục trùng tên
├── backend/                     # Docker Compose: Mosquitto + PostgreSQL + FastAPI + Cloudflared
│   ├── mosquitto/               # mosquitto.conf, passwd (KHÔNG commit), acl
│   └── app/                     # FastAPI, MQTT client, SQLAlchemy (7 bảng), APScheduler, Open-Meteo
├── firebase/                    # Deploy lên Firebase (Hosting + Cloud Functions)
│   ├── hosting/                 # Web dashboard HTML/JS + mô hình bệnh lá TensorFlow.js
│   └── functions/               # Cloud Functions (Python): AI lượng nước + Isolation Forest
├── hardware/                    # sơ đồ đấu nối, ảnh mạch, linh kiện
└── docs/                        # báo cáo, slide
```

Quy tắc Arduino: file `.ino` phải nằm trong thư mục trùng tên. Tên file/thư mục: chữ thường, gạch dưới, không dấu, không khoảng trắng.

## Phần cứng

Board: **ESP32-S3 DevKitC N16R8** (2 cổng USB-C). Dùng **cổng COM/UART (chip CH343)** để nạp và xem Serial; cổng USB gốc hay mất kết nối.

### Bảng chân (nguồn sự thật — sửa ở đây khi đổi dây)

| Thiết bị | Chân thiết bị | ESP32-S3 / nguồn |
| --- | --- | --- |
| Độ ẩm đất điện dung v1.2 | VCC / GND / AOUT | 3V3 / GND / **GPIO4** |
| Ánh sáng (quang trở) | VCC / GND / AO | 3V3 / GND / **GPIO5** |
| DHT11 (module 3 chân) | + / − / S | 3V3 / GND / **GPIO17** |
| Relay 2 kênh SRD-05VDC | VCC / IN1 | 3V3 / **GPIO38** (IN2 dự phòng) |
| Relay — cuộn hút | JD-VCC / GND | 5V / GND của **HW-131** (đã rút jumper) |
| Bơm chìm mini 3–5V | đỏ / đen | ốc NO relay 1 / GND HW-131; COM relay 1 ← 5V HW-131 |
| Cảm biến mưa (chưa mua) | DO hoặc AO | dự kiến **GPIO6** |
| Cảm biến mực nước (chưa mua) | — | dự kiến **GPIO7** |

### Nguồn
- ESP32: USB riêng. Relay + bơm: **HW-131** cấp qua USB 5V (bật nút nguồn, jumper ở 5V).
- Không bao giờ lấy điện cho relay/bơm từ ESP32 → sụt áp, ESP32 reset, không nạp được code.
- Cần thêm tụ 470–1000 µF + diode 1N4007 song song bơm để dập nhiễu (chưa gắn).
- LM2596 + adapter chỉnh áp: phương án dự phòng, chưa dùng.

### Ràng buộc chân
- Cảm biến analog chỉ dùng **ADC1 (GPIO1–10)**; ADC2 (GPIO11–20) không đọc được khi bật WiFi.
- Không dùng: GPIO0, 3, 45, 46 (strapping), 19/20 (USB), **35–37 (PSRAM octal của bản N16R8)**.

## Firmware

- Arduino IDE 2, core **Arduino-ESP32 3.x**, board **ESP32S3 Dev Module**.
- Khi nạp qua cổng COM/UART: **USB CDC On Boot = Disabled**, Serial **115200**.
- Thư viện: `DHT sensor library` + `Adafruit Unified Sensor` (Adafruit).

### Hằng số hiện tại
- Hiệu chuẩn đất (đo 12/12/2026): `SOIL_DRY = 2620` (không khí), `SOIL_WET = 960` (nước). Ướt hơn → số nhỏ hơn.
- Ngưỡng tạm (chỉnh khi có đất thật): bật bơm < 35%, tắt ≥ 60%.
- An toàn: bơm tối đa 15 s/lần, nghỉ ngấm 60 s, không tự tưới 15 s đầu sau khởi động, raw ngoài 500–3300 = cảm biến lỗi → không tưới.
- Relay **kích mức THẤP**: LOW = bật. Luôn `digitalWrite(PIN_RELAY, HIGH)` **trước** `pinMode(OUTPUT)`.

### Chế độ tưới
1. Hẹn giờ — chưa làm (cần NTP qua WiFi).
2. Cảm biến — **xong**.
3. Thủ công — **xong** qua Serial (`on`, `off`, `auto`, `status`); sau này nhận lệnh từ Firebase.
4. AI tự quyết — chưa làm.

Mọi chế độ: chặn bơm khi bồn hết nước (khi có cảm biến mực nước); mất WiFi → tự về chế độ cảm biến.

### Quy ước code
- Comment và chuỗi Serial **không dấu** (tránh lỗi font trên Serial Monitor).
- Không dùng `delay()` dài trong `loop()`; dùng `millis()`.
- Gom các con số cần chỉnh vào phần CẤU HÌNH đầu file (sau này là `config.h`).
- Tính năng mới thử trong `firmware/tests/` trước, chạy ổn mới gộp vào chương trình chính.

## Cloud, web, AI (kiến trúc MQTT + FastAPI + Firebase)
- **MQTT Broker (Mosquitto)** + **Backend Python (FastAPI)** + **PostgreSQL**: chạy qua Docker Compose trong `backend/` (trên laptop hoặc VPS), mở HTTPS ra ngoài qua **Cloudflare Tunnel**.
- **ESP32 ↔ MQTT**: `PubSubClient` + `ArduinoJson` (buffer 512 byte), topic `tuoicay/{deviceId}/telemetry|event|status|cmd|cmd/ack|config`, có Last Will (`offline`) và `config` retained.
- **Open-Meteo API** (miễn phí, không key): dự báo mưa + ET0 (backend lưu tạm 1 giờ).
- **Firebase Hosting**: chứa Web dashboard + **AI 3 – bệnh lá** (TensorFlow.js chạy trên trình duyệt).
- **Firebase Cloud Functions (Python, gói Blaze)**: chạy mỗi giờ gọi API backend (qua `X-API-Key`):
  - **AI 1 – lượng nước**: ET0 × Kc (cà phê ≈ 0,9–1,05, FAO-56) − mưa dự báo; thêm hồi quy / Random Forest (scikit-learn).
  - **AI 2 – bất thường**: luật cứng tại backend (bơm chạy mà độ ẩm không tăng, cảm biến vô lý) + Isolation Forest trên Cloud Functions.

## Lỗi đã gặp và cách xử lý
- `Could not open COMx` / error 31 / `Write timeout`: ESP32 reset liên tục do sụt áp hoặc nhiễu bơm, hoặc cổng USB gốc nhảy số COM. Xử lý: tắt HW-131 khi nạp, đóng Serial Monitor, dùng cổng COM/UART; nếu kẹt: giữ BOOT khi cắm cáp.
- `Access is denied` khi nạp: Serial Monitor đang giữ cổng → đóng trước khi Upload.
- Độ ẩm đất ra ~100–200 và nhảy: dây AOUT sai chân hoặc cảm biến mất nguồn.
- Relay đèn sáng nhưng không "tạch": JD-VCC chưa có 5V (HW-131 chưa bật / jumper chọn sai mức).

## Việc tiếp theo
- [ ] Chốt hạn nộp với giảng viên
- [ ] WiFi + NTP + MQTT (`cloud.h/.cpp`), publish `telemetry` và `status`
- [ ] Dựng `backend/` (Mosquitto, PostgreSQL, FastAPI) để thu dữ liệu `telemetry`
- [ ] Chế độ hẹn giờ (`APScheduler`) và config retained
- [ ] Mua: tua vít, tụ, diode, cảm biến mưa, mực nước, board đồng, chậu/đất/cây
- [ ] Tách firmware thành `config.h`, `sensors`, `pump`, `cloud`
- [ ] Web dashboard (Firebase Hosting) + Cloud Functions AI (Blaze)
