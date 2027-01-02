# Chạy và kiểm thử trên Windows

[Tổng quan](README.md) · [Việc còn lại](viec_con_lai.md)

**Đã cấu hình máy này?** Bắt đầu ở mục 2. **Máy mới?** Làm từ mục 1. **Chưa có ESP32?** Làm đến hết mục 5. Các lệnh gọi trực tiếp Python của môi trường ảo, nên PowerShell không cần chạy `Activate.ps1`.

Mỗi terminal mới đều bắt đầu bằng lệnh sau. Nếu lưu repo chỗ khác, thay đường dẫn tương ứng.

```powershell
Set-Location D:\Project\iot_final\tree-planting
```

## 1. Chuẩn bị lần đầu

Cài Python 3.11 trở lên và Mosquitto 2.x có cả `mosquitto.exe` và `mosquitto_passwd.exe`. Script tìm chương trình qua PATH hoặc `C:\Program Files\mosquitto`. PostgreSQL cài trên máy chỉ cần cho kiểm thử tích hợp riêng.

```powershell
python --version
if (!(Test-Path backend\.venv\Scripts\python.exe)) { python -m venv backend\.venv }
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe -m pip install pytest cryptography
if (!(Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
```

Trong Supabase, chọn đúng project. Với project mới, vào SQL Editor chạy [schema.sql](../backend/schema.sql) bằng tài khoản quản trị. Trong Authentication → Users, tạo người dùng email đã xác nhận và có mật khẩu. Sao chép UID của người được phép điều khiển.

Mở `backend/.env` bằng trình soạn thảo cục bộ. Xóa chú thích chứa thông tin đăng nhập thử nếu có. Không gửi ảnh file này lên nhóm.

| Biến | Giá trị cần điền |
| --- | --- |
| `DATABASE_URL` | URI PostgreSQL từ Connect → Session pooler, cổng 5432. Thay cả phần giữ chỗ bằng mật khẩu database đã URL-encode, giữ `sslmode=require`. |
| `SUPABASE_URL` | Project URL dạng `https://PROJECT.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | Publishable key của cùng project |
| `OPERATOR_IDS` | Mảng JSON các UID, ví dụ `["11111111-1111-4111-8111-111111111111"]`. Thay UUID ví dụ bằng UID thật. |
| `DEVICE_ID` | Dùng `esp32-01` cho một mạch. Phải khớp tên trong topic và header của firmware. |
| `CORS_ORIGINS` | Mảng JSON địa chỉ frontend, ví dụ `["http://localhost:5173"]` |
| `MQTT_*` | Lần đầu dùng local giữ host, user, password trống. Script ở mục 2 tạo thông tin kết nối. |

Phân biệt ba mật khẩu. URI dùng mật khẩu PostgreSQL, đăng nhập Swagger dùng tài khoản Supabase Auth, tài khoản broker do script sinh tự động. Không sao chép mật khẩu database lên ESP32.

## 2. Khởi động hằng ngày

**Kiểm tra trước** để tránh mở hai tiến trình trùng cổng.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 1883,8000 -ErrorAction SilentlyContinue |
    Select-Object LocalAddress,LocalPort,OwningProcess
```

Nếu cả hai đã chạy đúng dự án, thử mục 3 trước. Nếu cổng thuộc ứng dụng khác, kiểm tra tiến trình và không tắt tùy tiện.

**Terminal 1 • Broker trên laptop**

```powershell
.\backend\.venv\Scripts\python.exe mqtt\local.py
```

Giữ terminal mở. Broker dùng `127.0.0.1:1883` và chỉ cho máy này kết nối. Script cập nhật nhóm biến MQTT trong `backend/.env`. Khi cần mạch thật, thay lệnh này bằng mục 6.

**Terminal 2 • Backend**

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn main:create_app --factory --app-dir backend --reload --reload-dir backend
```

Đợi `Application startup complete` rồi chờ thêm vài giây để MQTT kết nối. Chạy một worker. Nếu vừa đổi `.env`, dừng terminal backend bằng Ctrl+C và chạy lại lệnh trên.

## 3. Kiểm tra kết nối và đăng nhập

**Terminal 3** dùng cho các lệnh kiểm tra.

**Tài khoản test API của nhóm**

| Email | Mật khẩu |
| --- | --- |
| `test@gmail.com` | `123456` |

Chỉ dùng trong môi trường thử nghiệm. Trước khi chia sẻ công khai, xóa mật khẩu khỏi tài liệu và đổi mật khẩu nếu tài khoản còn hoạt động.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
.\backend\.venv\Scripts\python.exe backend\login.py
```

1. Kết quả health mong đợi là `database = ok` và `mqtt = True`. API này không cần đăng nhập.
2. Khi `login.py` hỏi `Email` và `Password`, nhập thông tin trong bảng trên. Mật khẩu không hiện khi gõ. Nhấn Enter rồi sao chép toàn bộ access token trả về trong terminal. Không chụp ảnh hoặc commit token.
3. Mở [Swagger](http://127.0.0.1:8000/docs). Trước khi đăng nhập, thử `GET /api/status` để xác nhận 401.
4. Nhấn **Authorize**, chỉ dán token, không thêm `Bearer`. Chọn **Authorize → Close**.
5. Mở từng endpoint, chọn **Try it out → Execute**. Đọc **Response code** và **Response body**. Dùng **Logout** trong Authorize khi xong.

## 4. Thử API đọc dữ liệu

| Gọi trong Swagger | Kết quả mong đợi |
| --- | --- |
| `GET /api/control` | 200, có `revision` và `config`. Lưu riêng phần config trước khi thử thay đổi. |
| `GET /api/status` | 200, có ID thiết bị. Khi chưa có ESP32 có thể thấy `online=false`, `reported=null` hoặc trạng thái cũ. |
| `GET /api/sensors/current` | 200 có số đo gần nhất hoặc 404 khi chưa có mẫu. Kiểm tra `updatedAt` để tránh dùng mẫu cũ. |
| `GET /api/sensors/history?limit=10` | Mảng tối đa 10 mẫu, mới nhất trước. Chưa có dữ liệu sẽ nhận `[]`. |
| `GET /api/sensors/history?start=10&end=1` | 422 do khoảng thời gian ngược. Timestamp hợp lệ dùng giây Unix. |
| `GET /api/commands?limit=5` | Danh sách tối đa 5 lệnh. `result=null` nghĩa là chưa ghi nhận ACK. |
| `GET /api/weather?latitude=10.03&longitude=105.78` | Dự báo 3 ngày có lượng mưa và ET0. Dùng tọa độ thật khi triển khai. |
| `GET /api/recommendation` | Có mẫu thì trả `source=thresholds`, quyết định và cảnh báo. Chưa có mẫu thì trả 404. |

Có thể đối chiếu trong Supabase SQL Editor bằng truy vấn chỉ đọc sau. Nếu đổi DEVICE_ID, thay giá trị trong cả ba câu.

```sql
select id, revision, status from irrigation.devices where id = 'esp32-01';
select to_timestamp(ts) as measured_at, data from irrigation.readings
where device = 'esp32-01' order by ts desc limit 5;
select to_timestamp(created) as sent_at, payload, result from irrigation.commands
where device = 'esp32-01' order by created desc limit 5;
```

## 5. Test tự động không cần mạch

**MQTT độc lập** dùng broker tạm trên cổng ngẫu nhiên, giả lập mạch và lưu dữ liệu trong bộ nhớ. Không tạo bản ghi trong Supabase, vì thế không mong đợi Swagger xuất hiện mẫu sau khi chạy.

```powershell
.\backend\.venv\Scripts\python.exe mqtt\test_flow.py
```

Mong đợi `PASS: config telemetry status command ack`. Ca này thử lệnh tắt, không thử đóng relay thực tế.

**Backend** chạy từ thư mục backend để các import đúng đường dẫn.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q test_backend.py
```

Nếu chưa đặt `TEST_DATABASE_URL`, kết quả là `1 passed, 3 skipped`. Để chạy đủ, tạo database **trống, riêng cho test** tên `irrigation_test` trên PostgreSQL local bằng pgAdmin hoặc SQL Editor kết nối máy local với lệnh `CREATE DATABASE irrigation_test;`. Chỉ tạo một lần. Tài khoản test cần quyền tạo schema. Không dùng URI Supabase đang vận hành.

Trong cùng terminal tại `backend`, dùng tài khoản PostgreSQL local. Lệnh sau hỏi mật khẩu mà không ghi mật khẩu vào lịch sử PowerShell.

```powershell
$cred = Get-Credential -UserName postgres -Message "PostgreSQL test local"
$pw = [Uri]::EscapeDataString($cred.GetNetworkCredential().Password)
$env:TEST_DATABASE_URL = "postgresql://postgres:$pw@127.0.0.1:5432/irrigation_test"
try {
    .\.venv\Scripts\python.exe -m pytest -q test_backend.py
} finally {
    Remove-Item Env:TEST_DATABASE_URL
    Remove-Variable pw,cred
}
Set-Location ..
```

Mong đợi `4 passed`. Các ca kiểm tra giới hạn cấu hình, Auth, dữ liệu trùng, điều kiện chặn bơm, ACK, lịch và lỗi thời tiết. Test ghi dữ liệu giả vào database thử và mô phỏng các dịch vụ bên ngoài.

## 6. Đưa ESP32 vào mạng LAN

**Ngắt nguồn bơm trước khi nạp và trong suốt lần thử đầu.** Chế độ tự động có thể khởi động lại khi mất mạng. Để ESP32 cấp điện riêng qua USB. Không dựa vào nút tắt trên web khi thao tác với dây.

1. Laptop và ESP32 dùng cùng LAN, ESP32 cần WiFi 2,4 GHz. Cần Internet để đồng bộ NTP. Chạy `ipconfig`, chọn IPv4 của card WiFi đang dùng.
2. Dừng broker local bằng Ctrl+C ở terminal 1. Không mở đồng thời hai broker. Từ thư mục repo chạy lệnh dưới, thay IP ví dụ bằng IPv4 của laptop.

```powershell
.\backend\.venv\Scripts\python.exe mqtt\local.py --lan 192.168.1.20
```

3. Backend vẫn kết nối qua loopback 1883. ESP32 dùng TLS cổng 8883. Nếu Windows hỏi quyền mạng, chỉ cho phép LAN riêng tin cậy. Không mở cổng ra Internet.
4. Mở `firmware/watering_esp32/tree_watering_esp32/`. Kiểm tra `mqtt_local.h` đã sinh. WiFi nhập sau khi nạp, qua mạng `TuoiCay-XXXX`, xem [hướng dẫn](thong_so_nguoi_dung.md). Đổi IP laptop thì tạo lại header và nạp lại.
5. Arduino IDE 2 dùng ESP32 core 3.x, board **ESP32S3 Dev Module**, cổng COM/UART, **USB CDC On Boot = Disabled**, Serial 115200. Cài ArduinoJson 7, DHT sensor library và Adafruit Unified Sensor. Mở [sketch](../firmware/watering_esp32/tree_watering_esp32/tree_watering_esp32.ino), Verify rồi Upload.
6. Chờ đồng bộ giờ. Trong Swagger kiểm tra `online=true` và `reported.revision` khớp `revision`. Đối chiếu `soilRaw` với Serial, kiểm tra mẫu tiếp theo sau khoảng 5 phút. Nếu thấy `MQTT disabled`, kiểm tra `mqtt_local.h` và nạp lại.

## 7. Thử lệnh, lịch và tình huống lỗi

Chỉ làm trên thiết bị thử đã ngắt nguồn bơm. **PUT thay toàn bộ cấu hình** và được lưu lâu dài. Sao lưu đối tượng `config` từ GET trước khi sửa. Không gửi cả lớp ngoài chứa `revision`.

### Chuyển sang manual

Trong `PUT /api/control` gửi

```json
{
  "mode": "manual",
  "auto": {"soilOnPct": 35, "soilOffPct": 60, "maxPumpSec": 15, "soakSec": 60},
  "schedule": {"enabled": false, "times": ["06:00", "17:00"], "durationSec": 5}
}
```

Đợi `reported.activeMode=manual` và hai revision bằng nhau. Nếu `queued=false`, cấu hình đã lưu nhưng chưa xếp gửi. Kiểm tra broker và trạng thái trước khi tiếp tục.

### Thử POST /api/control/manual

| Thứ tự | Body | Kết quả cần kiểm tra |
| --- | --- | --- |
| 1 | `{"pump":false}` | 202 nếu broker sẵn sàng. Đối chiếu ACK và trạng thái tắt. |
| 2 | `{"pump":true,"durationSec":16}` | 422 do vượt giới hạn. Không có lệnh bật hợp lệ. |
| 3 | `{"pump":true,"durationSec":3}` | Khi đủ điều kiện, 202. Xem Serial và đèn relay, kiểm tra ACK. Đầu ra phải tự tắt sau khoảng 3 giây. |
| 4 | Lặp bước 3 ngay sau khi tắt | 409 trong thời gian nghỉ. Với mẫu trên backend chặn khoảng 75 giây tính từ lần bắt đầu. |

Nếu bước 3 trả 409, đọc `detail`. Cần trạng thái mới trong 30 giây, số đo đất hợp lệ trong 360 giây, không có cảnh báo mưa hay cạn bồn và hết thời gian nghỉ. ESP32 tự kiểm tra thêm, lệnh có thể bị thiết bị từ chối dù API trả 202. Đối chiếu ID trong `GET /api/commands`. Không gửi lệnh bật liên tục khi chưa có ACK.

### Hẹn giờ, mất kết nối và khôi phục

1. Dùng lại body cấu hình trên, đổi `mode` thành `schedule`, đặt `schedule.enabled` thành `true`, `times` thành mảng chứa một giờ Việt Nam cách hiện tại vài phút, `durationSec` bằng 3. Đợi xác nhận revision. Đất phải dưới ngưỡng tắt, cảm biến hợp lệ và hết thời gian nghỉ. Quan sát một lần bật trong phút đó.
2. Vẫn giữ nguồn bơm ngắt. Dừng broker, xem `/health` chuyển `mqtt=false` và sau hơn 30 giây `/api/status` báo offline. Gọi lệnh tắt lúc backend mất broker sẽ nhận 503. Quan sát ESP32 về auto sau khi phát hiện mất kết nối.
3. Khởi động lại broker với cùng `--lan`, chờ đồng bộ trạng thái. Khôi phục **config ban đầu** qua PUT, kiểm tra revision và trạng thái. Nếu cấu hình gốc là auto, máy có thể yêu cầu tưới ngay khi đất khô.
4. Ghi kết quả theo [mẫu nghiệm thu](viec_con_lai.md). Chỉ cấp nguồn bơm sau khi đã kiểm tra các điều kiện bảo vệ tại chỗ.

## 8. Chẩn đoán nhanh và dừng chương trình

| Hiện tượng | Kiểm tra đầu tiên |
| --- | --- |
| PowerShell chặn Activate.ps1 | Gọi thẳng Python trong `.venv` như các lệnh trên. |
| `ModuleNotFoundError` | Kiểm tra terminal đang ở đúng thư mục và đã cài requirements bằng cùng Python. |
| Cổng 8000 hoặc 1883 đang dùng | Xem OwningProcess ở mục 2. Dùng lại dịch vụ đúng dự án hoặc dừng đúng terminal cũ. |
| Backend không khởi động | Kiểm tra URI, mật khẩu URL-encode, mạng, ba bảng, mảng UID và publishable key. |
| login.py báo 400 | Kiểm tra email đầy đủ, mật khẩu Auth, xác nhận email và đúng project. |
| 401 / 403 | Đăng nhập lại lấy token mới. Với 403 kiểm tra UID trong OPERATOR_IDS và khởi động lại backend. |
| mqtt=true nhưng ESP32 offline | Kiểm tra chế độ LAN, IP, WiFi, NTP, firewall, chứng chỉ và DEVICE_ID. |
| Không có số đo | Kiểm tra lần gửi đầu, timestamp Unix giây và tên topic theo [giao thức](../backend/README.md). |
| Weather trả 502 | Kiểm tra kết nối từ máy backend tới Open-Meteo. |

Để dừng an toàn, ngắt nguồn bơm trước, sau đó Ctrl+C ở terminal backend và broker. Tắt backend không đảm bảo ESP32 ngừng tự tưới.
