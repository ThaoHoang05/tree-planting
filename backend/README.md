# Backend tưới cây

FastAPI phục vụ một ESP32. Supabase PostgreSQL lưu số đo, cấu hình, trạng thái và nhật ký lệnh. Supabase Auth xác thực người vận hành. Cần broker MQTT riêng để ESP32 và backend trao đổi bản tin. Không cần Firebase.

## 1. Chuẩn bị Supabase

1. Tạo project. Trong SQL Editor chạy toàn bộ `backend/schema.sql` một lần bằng tài khoản quản trị của project. Có thể chạy lại để tạo bảng còn thiếu. Không import `init_db.json`.
2. Trong Authentication → Users tạo tài khoản người vận hành. Sao chép UUID vào danh sách `OPERATOR_IDS`.
3. Trong Connect lấy PostgreSQL URI của Session pooler (cổng 5432) hoặc Direct connection nếu máy hỗ trợ. Điền mật khẩu database đã mã hóa URL vào URI, giữ `sslmode=require`. Backend dùng quyền chủ sở hữu các bảng. Schema `irrigation` có RLS và không cần mở qua Data API.
4. Lấy Project URL và publishable key trong phần cấu hình API. Không đưa DATABASE_URL hay mật khẩu broker vào frontend, firmware hoặc Git.

## 2. Chạy trên Windows

Từ thư mục `tree-planting`, dùng Python 3.11 trở lên.

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env -NoClobber
```

Điền các giá trị trong `.env`. Ví dụ định dạng danh sách là `OPERATOR_IDS=["UUID-cua-user"]` (thay bằng UUID thật). `CORS_ORIGINS` là danh sách địa chỉ frontend gồm cả giao thức và cổng. Có thể để trống MQTT_HOST khi chỉ thử API. Dùng TLS cho broker qua Internet. Mỗi tài khoản MQTT chỉ được phép đọc và ghi các topic đúng vai trò.

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:create_app --factory --host 127.0.0.1 --port 8000
```

Chạy một worker để tránh nhiều MQTT client cùng xử lý thiết bị. Mở [Swagger](http://127.0.0.1:8000/docs) và [health](http://127.0.0.1:8000/health). Chỉ mở API ra Internet sau khi cấu hình HTTPS. Nếu thiếu thông tin Supabase bắt buộc, ứng dụng sẽ từ chối khởi động.

## 3. Thử API

Frontend đăng nhập bằng Supabase Auth rồi gửi `Authorization: Bearer <access_token>`. Để lấy token thử trong PowerShell khi chưa có frontend, chạy trong thư mục backend sau khi điền .env. Mật khẩu nhập tương tác, không lưu trong lịch sử lệnh.

```powershell
.\.venv\Scripts\python.exe login.py
```

Trong Swagger chọn Authorize, dán riêng access token. Không chia sẻ token. Người dùng đã đăng nhập nhưng không nằm trong OPERATOR_IDS nhận 403.

| API | Chức năng |
| --- | --- |
| GET /health | Kết nối PostgreSQL và MQTT, không cần đăng nhập |
| GET /api/status | Trạng thái ESP32 báo về, thời điểm liên lạc và phiên bản cấu hình mong muốn |
| GET /api/sensors/current | Số đo mới nhất, trả 404 nếu chưa có |
| GET /api/sensors/history?start=0&limit=288 | Mới nhất trước, lọc start/end theo Unix giây, tối đa 2.000 bản ghi |
| GET /api/control | Cấu hình mong muốn và revision |
| PUT /api/control | Thay toàn bộ cấu hình, trường bỏ qua dùng mặc định |
| POST /api/control/manual | Gửi lệnh, ví dụ `{"pump":true,"durationSec":5}` hoặc `{"pump":false}` |
| GET /api/commands | Nhật ký lệnh và ACK, result=null khi chưa có xác nhận |
| GET /api/weather?latitude=10.03&longitude=105.78 | Dự báo mưa và ET0 ba ngày từ Open-Meteo |
| GET /api/recommendation | Gợi ý theo ngưỡng và cảnh báo từ số đo mới nhất. Không tự bật bơm |

Ví dụ PUT /api/control, dùng phần config bên trong kết quả GET làm body để giữ các thiết lập khác.

```json
{
  "mode": "manual",
  "auto": {"soilOnPct":35,"soilOffPct":60,"maxPumpSec":15,"soakSec":60},
  "schedule": {"enabled":false,"times":["06:00","17:00"],"durationSec":10}
}
```

Chế độ hợp lệ gồm auto, manual và schedule. Với schedule, đặt enabled=true và cung cấp giờ Việt Nam. ESP32 thực thi lịch theo NTP. Backend chỉ lưu và đồng bộ lịch. Chế độ AI bị khóa tới khi có mô hình được kiểm chứng.

## 4. Giao thức ESP32

Tiền tố mặc định `irrigation/esp32-01/`. Thay esp32-01 bằng DEVICE_ID. Mọi timestamp dùng Unix giây UTC, không dùng millis(). Dùng QoS 1, chỉ giữ lại bản tin config. Dữ liệu dưới đây minh họa cấu trúc, thay timestamp bằng thời gian thực.

ESP32 gửi ba topic sau, mỗi dòng là một bản tin độc lập theo thứ tự telemetry, status, ack.

```jsonl
{"updatedAt":1800000000,"soilRaw":2200,"soilPct":25,"soilOk":true,"lightRaw":1200,"lightPct":70,"temp":28.5,"hum":72,"dhtOk":true,"rain":null,"waterLevelOk":null,"pumpOn":false}
{"lastSeen":1800000000,"pumpOn":false,"activeMode":"manual","revision":2,"reason":"ready","lastWateredAt":0}
{"commandId":"a2a10ca3-2210-4477-8135-871c199acd07","accepted":true,"reason":"started","updatedAt":1800000001}
```

- **telemetry** gửi mỗi 5 phút. Khi DHT lỗi dùng dhtOk=false và null cho temp, hum. Cảm biến mưa hoặc mực nước chưa lắp dùng null. Bản tin cùng giây chỉ lưu một lần.
- **status** gửi mỗi 10–15 giây và ngay khi đổi trạng thái. revision là phiên bản đã áp dụng. lastWateredAt là thời điểm bắt đầu tưới gần nhất hoặc 0. Sau 30 giây không có status, thiết bị được coi là offline.
- **ack** phản hồi từng commandId, kể cả khi từ chối. HTTP 202 chỉ có nghĩa là đã xếp lệnh gửi. Xem reported.pumpOn để biết trạng thái thực tế.

ESP32 đăng ký hai topic sau.

- **config** nhận `{"revision":2,"config":{...}}` giống GET /api/control. Chỉ áp dụng phiên bản mới hơn, sau đó báo status. Nếu queued=false, cấu hình đã lưu và sẽ được gửi lại khi broker kết nối hoặc thiết bị báo phiên bản cũ.
- **command** nhận `{"commandId":"...","issuedAt":1800000000,"expiresAt":1800000010,"revision":2,"pump":true,"durationSec":5}`. Không thực thi lặp commandId. Bỏ qua lệnh bật đã hết hạn, sai revision hoặc khi chưa đồng bộ đồng hồ. Ưu tiên lệnh tắt. Khi thử lần đầu hãy ngắt nguồn bơm.

Backend chỉ cho bật khi manual đã được xác nhận, số đo đất hợp lệ trong 360 giây, không có báo mưa/cạn nước và đã hết thời gian nghỉ. Khi không có cảm biến mực nước, backend không phát hiện được cạn bồn. ESP32 phải tự bảo vệ ngay tại thiết bị, kiểm tra cảm biến trước khi bật, giới hạn 15 giây, nghỉ ít nhất 60 giây, không tự tưới trong 15 giây đầu và về auto khi mất mạng. Xem [cách chạy Mosquitto và bật MQTT trên ESP32](../mqtt/README.md).

## 5. Kiểm thử

Chỉ dùng PostgreSQL riêng cho test. Bộ test tạo schema và ghi dữ liệu thử với ID ngẫu nhiên. Không dùng database thật. Supabase Auth, MQTT và thời tiết được mô phỏng.

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
$env:TEST_DATABASE_URL="postgresql://USER:PASSWORD@localhost:5432/irrigation_test"
.\.venv\Scripts\python.exe -m pytest -q
```
