# CLAUDE.md — Hệ thống tưới cây công nghiệp thông minh

Đồ án nhóm 3 người dùng ESP32-S3, MQTT, web dashboard và 3 tính năng AI. Cây trong bảng AI là cây của từng bộ dữ liệu tham khảo. Nhóm chưa chốt cây trồng cho mô hình thực tế.

Hạn nộp dự kiến **25–26/12/2026** (chưa chốt với giảng viên).

Kế hoạch chi tiết: https://claude.ai/artifact/1ExnksNJ5cgjhiM5YweDzo

## Cấu trúc thư mục dự kiến

```text
tree-planting/
├── firmware/
│   ├── tree_watering_esp32/
│   └── tests/
├── backend/
│   ├── main.py
│   ├── database.py
│   ├── mqtt_service.py
│   └── requirements.txt
├── frontend/
│   ├── index.html
│   ├── css/
│   └── js/
├── ai/
├── mqtt/
├── hardware/
├── docs/
├── .gitignore
├── CLAUDE.md
├── README.md
└── LICENSE
```

Sketch chính hiện nằm tại `firmware/watering_esp32/tree_watering_esp32/tree_watering_esp32.ino`. Không commit `mqtt_local.h` (địa chỉ, tài khoản MQTT). WiFi do người dùng nhập qua mạng `TuoiCay-XXXX` (`wifi_setup.h`), lưu trong flash; giữ nút BOOT 5 giây để đổi.

Quy tắc Arduino: file `.ino` phải nằm trong thư mục trùng tên. Tên file/thư mục: chữ thường, gạch dưới, không dấu, không khoảng trắng.

## Phần cứng

Board: **ESP32-S3 DevKitC N16R8** (2 cổng USB-C). Dùng **cổng COM/UART (chip CH343)** để nạp và xem Serial; cổng USB gốc hay mất kết nối.

### Bảng chân (nguồn sự thật — sửa ở đây khi đổi dây)

| Thiết bị | Chân thiết bị | ESP32-S3 / nguồn |
| --- | --- | --- |
| Độ ẩm đất điện dung v1.2 | VCC / GND / AOUT | 3V3 / GND / **GPIO4** |
| Ánh sáng (quang trở) | VCC / GND / AO | 3V3 / GND / **GPIO5** |
| DHT11 (module 3 chân) | + / − / S | 3V3 / GND / **GPIO17** |
| Relay 2 kênh SRD-05VDC | VCC / IN1 / IN2 | 3V3 / **GPIO18** (bơm) / **GPIO8** (dự phòng) |
| Relay — cuộn hút | JD-VCC / GND | 5V / GND của **HW-131** (đã rút jumper) |
| Bơm chìm mini 3–5V | đỏ / đen | ốc NO relay 1 / GND HW-131; COM relay 1 ← 5V HW-131; kèm diode 1N4007 + tụ 1000 µF |
| Cảm biến mưa (chưa lắp, `USE_RAIN = false`) | + / − / DO | 3V3 / GND / **GPIO6** |
| Cảm biến mực nước HW-038 | + / − / S | 3V3 / GND / **GPIO7** |

### Nguồn
- ESP32: USB riêng. Relay + bơm: **HW-131** cấp qua USB 5V (bật nút nguồn, jumper ở 5V).
- Không bao giờ lấy điện cho relay/bơm từ ESP32 → sụt áp, ESP32 reset, không nạp được code.
- Chống nhiễu bơm trên board hàn: tụ 1000 µF + diode 1N4007 song song bơm.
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
- Relay **kích mức THẤP**: LOW = bật. Luôn `digitalWrite(PIN_RELAY1, HIGH)` **trước** `pinMode(OUTPUT)`.

### Chế độ tưới
1. Hẹn giờ — chưa làm (cần NTP qua WiFi).
2. Cảm biến — **xong**.
3. Thủ công — **xong** qua Serial (`on`, `off`, `auto`, `status`); sau này nhận lệnh qua MQTT.
4. AI tự quyết — chưa làm.

Mọi chế độ: chặn bơm khi bồn hết nước (khi có cảm biến mực nước) và khi đang cài WiFi; không tự tưới khi người dùng chưa lưu cấu hình lần đầu (`revision > 1`); mất WiFi → tự về chế độ cảm biến.

### Quy ước code
- Comment và chuỗi Serial **không dấu** (tránh lỗi font trên Serial Monitor).
- Không dùng `delay()` dài trong `loop()`; dùng `millis()`.
- Gom các con số cần chỉnh vào phần CẤU HÌNH đầu file (sau này là `config.h`).
- Tính năng mới thử trong `firmware/tests/` trước, chạy ổn mới gộp vào chương trình chính.

## MQTT, backend và web (dự kiến)

- ESP32 gửi số liệu cảm biến qua MQTT mỗi 5 phút, nhận lệnh điều khiển và báo trạng thái bơm.
- Backend Python lưu lịch sử vào cơ sở dữ liệu và cung cấp API cho dashboard theo dõi, điều khiển và xem khuyến nghị tưới.
- Open-Meteo cung cấp dự báo mưa và ET0 để hỗ trợ tính nhu cầu nước.

## AI và bộ dữ liệu tham khảo

| Tính năng | Cây trong bộ dữ liệu | Quốc gia và nguồn | Mục tiêu |
| --- | --- | --- | --- |
| AI 1 – Dự đoán nhu cầu tưới | Lúa | Indonesia · [Smart Drip Irrigation System](https://data.mendeley.com/datasets/6tgywdm28j/1) | Dự đoán khi nào cần tưới từ độ ẩm đất, nhiệt độ, độ ẩm không khí và ánh sáng. |
| AI 2 – Phát hiện bất thường | Khoai môn (Keladi) và hoa nhài (Jasmine) | Malaysia · [IoT-based Smart Irrigation Dataset](https://data.mendeley.com/datasets/8h6s8y3gz2/1) | Phát hiện số đo bất thường hoặc độ ẩm đất không tăng sau khi tưới. |
| AI 3 – Tối ưu tưới theo giai đoạn sinh trưởng | Lúa | Indonesia · [Smart Drip Irrigation System](https://data.mendeley.com/datasets/6tgywdm28j/1) | Điều chỉnh ngưỡng và tần suất tưới theo giai đoạn phát triển của cây lúa. |

Trước khi huấn luyện, kiểm tra các cột về tuổi cây, giai đoạn sinh trưởng, trạng thái bơm và lượng nước thực đo. Nếu chỉ có nhãn bật/tắt bơm thì chưa thể suy ra số lít cần tưới. Hiệu chuẩn cảm biến và kiểm chứng khuyến nghị trên cây trồng thực tế trước khi cho AI điều khiển bơm.

## Lỗi đã gặp và cách xử lý
- `Could not open COMx` / error 31 / `Write timeout`: ESP32 reset liên tục do sụt áp hoặc nhiễu bơm, hoặc cổng USB gốc nhảy số COM. Xử lý: tắt HW-131 khi nạp, đóng Serial Monitor, dùng cổng COM/UART; nếu kẹt: giữ BOOT khi cắm cáp.
- `Access is denied` khi nạp: Serial Monitor đang giữ cổng → đóng trước khi Upload.
- Độ ẩm đất ra ~100–200 và nhảy: dây AOUT sai chân hoặc cảm biến mất nguồn.
- Relay đèn sáng nhưng không "tạch": JD-VCC chưa có 5V (HW-131 chưa bật / jumper chọn sai mức).

## Việc tiếp theo
- [ ] Chốt hạn nộp với giảng viên
- [ ] WiFi + MQTT, gửi dữ liệu mỗi 5 phút
- [ ] Chế độ hẹn giờ (NTP)
- [ ] Mua: tua vít, tụ, diode, cảm biến mưa, mực nước, board đồng, chậu/đất/cây
- [ ] Tách code thành `config.h`, `sensors`, `pump`, `mqtt_client`
- [ ] Web dashboard + 3 tính năng AI
