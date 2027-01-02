# Luồng thiết lập và thông số cho người dùng config

[Tổng quan](README.md) · [Chạy và kiểm thử](chay_va_kiem_thu.md) · [API và giao thức MQTT](../backend/README.md)

Người dùng đăng nhập để quản lý thiết bị. Lần đầu, họ phải cấu hình 8 thông số trước khi vào trang quản lý. ESP32 nhận cấu hình qua MQTT, không cần nạp lại firmware. Nguồn kiểm tra dữ liệu là [models.py](../backend/models.py). Khi đổi giới hạn, sửa cả `applyConfig()` trong [irrigation_mqtt.h](../firmware/watering_esp32/tree_watering_esp32/irrigation_mqtt.h) và tài liệu này.

## Luồng sử dụng

```mermaid
flowchart TD
    W[Cấp nguồn thiết bị lần đầu] --> W2[Nhập WiFi bằng điện thoại]
    W2 --> A[Đăng nhập]
    A --> B{Có quyền quản lý?}
    B -- Không --> X[Báo chưa được cấp quyền]
    B -- Có --> C{Thiết bị đã được cấu hình?}
    C -- Chưa, lần đầu --> D[Thiết lập thiết bị, bắt buộc]
    D --> E[Lưu cấu hình]
    E --> F[Chờ ESP32 áp dụng]
    F --> G[Trang quản lý]
    C -- Rồi --> G
    G -- Sửa cài đặt --> E
```

### 0. Kết nối WiFi cho thiết bị

ESP32 chưa có mạng thì web không liên lạc được, nên WiFi được nhập trực tiếp trên trang do ESP32 phát ra:

1. Cấp nguồn ESP32. Thiết bị chưa có WiFi sẽ phát mạng `TuoiCay-XXXX`, mật khẩu `tuoicay123`.
2. Nối điện thoại vào mạng đó. Trang cài đặt thường tự mở, nếu không thì vào `http://192.168.4.1`.
3. Chọn WiFi nhà (2.4 GHz), nhập mật khẩu và bấm Kết nối. ESP32 chỉ lưu khi kết nối thành công, sai thì cho nhập lại.
4. Nối điện thoại lại WiFi nhà rồi đăng nhập trang quản lý.

Đổi WiFi: giữ nút BOOT trên board 5 giây, hoặc gõ `wifi` trên Serial. Khi đang mở trang cài đặt, bơm bị chặn. Trang tự đóng sau 10 phút và ESP32 dùng lại WiFi cũ. Mất mạng tạm thời thì ESP32 tự kết nối lại, không cần nhập lại.

WiFi được lưu trong flash của ESP32, không gửi lên backend.

### 1. Đăng nhập

Frontend đăng nhập bằng email và mật khẩu qua Supabase Auth, sau đó gửi access token khi gọi API. Ngay sau khi đăng nhập, gọi `GET /api/control`:

| Kết quả | Frontend làm gì |
| --- | --- |
| 200, `revision = 1` | Lần đầu: chuyển tới trang thiết lập |
| 200, `revision > 1` | Đã thiết lập: vào trang quản lý |
| 401 | Về trang đăng nhập |
| 403 | Báo tài khoản chưa được cấp quyền quản lý |
| 503 | Báo lỗi máy chủ và cho thử lại. Không coi là lần đầu |

**"Lần đầu" tính theo thiết bị, không theo tài khoản.** Backend tạo thiết bị với `revision = 1`, mỗi lần lưu cấu hình tăng thêm 1. Khi một người đã thiết lập xong, người quản lý khác đăng nhập sẽ vào thẳng trang quản lý.

Kiểm tra này chạy mỗi khi mở ứng dụng và trước khi vào các trang quản lý, để không thể bỏ qua thiết lập bằng cách gõ thẳng địa chỉ.

### 2. Thiết lập lần đầu

Điền sẵn giá trị mặc định từ `config` của `GET /api/control`. Số thứ tự thông số theo [bảng bên dưới](#danh-sách-thông-số).

| Bước | Người dùng làm gì | Thông số |
| --- | --- | --- |
| 1. Kiểm tra thiết bị | Xem ESP32 online hay offline (`GET /api/status`). Nếu offline, hiện hướng dẫn nhập WiFi ở mục 0 | Không có |
| 2. Chọn chế độ | Theo cảm biến, hẹn giờ hoặc thủ công | 1 |
| 3. Ngưỡng độ ẩm | Chọn mức bật và mức tắt bơm | 2, 3 |
| 4. Giới hạn an toàn | Chọn thời gian bơm tối đa và thời gian nghỉ | 4, 5 |
| 5. Lịch tưới | Nhập giờ và thời gian tưới. Chỉ hiện khi chọn hẹn giờ, tự đặt `enabled=true` | 6, 7, 8 |
| 6. Xác nhận | Xem lại rồi bấm lưu, gọi `PUT /api/control` một lần với đủ 8 thông số | Tất cả |

- Bước 3 hiện ở mọi chế độ. ESP32 dùng ngưỡng này khi mất kết nối, và chế độ hẹn giờ bỏ qua lần tưới nếu đất đã đạt mức tắt.
- Chưa bấm lưu thì chưa có gì thay đổi. Người dùng thoát giữa chừng sẽ gặp lại trang thiết lập ở lần đăng nhập sau.
- Giữ nguyên mặc định vẫn phải bấm lưu để hoàn tất.
- Thiết bị offline vẫn được lưu. ESP32 nhận cấu hình khi kết nối lại.

### 3. Chờ thiết bị áp dụng

Sau khi lưu, hiện "đang chờ thiết bị" và kiểm tra `GET /api/status` vài giây một lần cho tới khi `online=true` và `reported.revision` bằng `revision`. Sau khoảng 30 giây chưa khớp thì cho vào trang quản lý, kèm thông báo "đã lưu, thiết bị chưa áp dụng".

### 4. Trang quản lý

- Số đo, trạng thái bơm và thiết bị, nút bơm tay.
- Mục Cài đặt sửa lại 8 thông số, dùng chung form và cách lưu với trang thiết lập.

## Danh sách thông số

| # | Trường JSON | Ý nghĩa | Kiểu | Mặc định | Giới hạn |
| --- | --- | --- | --- | --- | --- |
| 1 | `mode` | Chế độ tưới | string | `"auto"` | `auto`, `manual`, `schedule`. Giá trị `ai` đang khóa, trả 409 |
| 2 | `auto.soilOnPct` | Độ ẩm đất dưới mức này thì bật bơm (%) | number | 35 | 0–100, nhỏ hơn `soilOffPct` |
| 3 | `auto.soilOffPct` | Độ ẩm đất đạt mức này thì tắt bơm (%) | number | 60 | 0–100 |
| 4 | `auto.maxPumpSec` | Thời gian bơm tối đa mỗi lần (giây) | integer | 15 | 1–15 |
| 5 | `auto.soakSec` | Thời gian nghỉ cho nước ngấm (giây) | integer | 60 | 60–86400 |
| 6 | `schedule.enabled` | Bật lịch tưới | boolean | `false` | Phải là `true` khi `mode="schedule"` |
| 7 | `schedule.times` | Các giờ tưới, giờ Việt Nam | string[] | `[]` | Tối đa 24 mốc `HH:MM` (ví dụ `"06:00"`), không trùng |
| 8 | `schedule.durationSec` | Thời gian tưới mỗi mốc (giây) | integer | 10 | 1–15 |

Lưu ý:

- `maxPumpSec` và `soakSec` áp dụng cho cả ba chế độ dù nằm trong nhóm `auto`.
- Khi `schedule.enabled=true`, `times` phải có ít nhất một mốc và `durationSec` không vượt `maxPumpSec`, kể cả khi `mode` chưa phải `schedule`.
- `enabled=true` không tự chạy lịch. ESP32 chỉ tưới theo lịch khi `mode="schedule"`.
- Đến giờ hẹn, ESP32 bỏ qua lần tưới nếu đất đã đạt `soilOffPct`, cảm biến đất lỗi, bồn hết nước hoặc chưa hết thời gian ngấm.

## Đọc và lưu cấu hình

Mọi API dưới đây cần `Authorization: Bearer <access_token>`.

`GET /api/control` trả cấu hình đang lưu:

```json
{
  "revision": 3,
  "config": {
    "mode": "auto",
    "auto": {"soilOnPct": 35, "soilOffPct": 60, "maxPumpSec": 15, "soakSec": 60},
    "schedule": {"enabled": false, "times": [], "durationSec": 10}
  }
}
```

`PUT /api/control` nhận phần bên trong `config`, không gửi `revision`:

```json
{
  "mode": "schedule",
  "auto": {"soilOnPct": 35, "soilOffPct": 60, "maxPumpSec": 15, "soakSec": 60},
  "schedule": {"enabled": true, "times": ["06:00", "17:00"], "durationSec": 10}
}
```

**PUT thay toàn bộ cấu hình.** Trường bị bỏ qua trở về mặc định, không giữ giá trị cũ. Frontend cần GET trước, sửa trên bản nhận được rồi gửi lại đủ 8 thông số.

Kết quả gồm `revision` mới, `config` và `queued`.

| Mã | Ý nghĩa |
| --- | --- |
| 200 | Đã lưu. `queued=false` nghĩa là chưa gửi được sang MQTT, backend sẽ đồng bộ khi broker kết nối lại |
| 401 / 403 | Token sai hoặc hết hạn / tài khoản không nằm trong `OPERATOR_IDS` |
| 409 | `mode="ai"` chưa được bật |
| 422 | Giá trị sai kiểu, ngoài giới hạn hoặc có trường lạ |
| 503 | Database hoặc dịch vụ xác thực không sẵn sàng |

### Biết ESP32 đã áp dụng hay chưa

Lưu thành công chưa có nghĩa là ESP32 đã áp dụng. Gọi `GET /api/status`, cấu hình đã có hiệu lực khi `online=true` và `reported.revision` bằng `revision`. ESP32 báo trạng thái mỗi 10 giây và ngay khi áp dụng cấu hình. `reported` là `null` nếu thiết bị chưa từng kết nối.

ESP32 tắt bơm đang chạy mỗi khi áp dụng cấu hình mới. Khi mất kết nối, thiết bị chạy chế độ `auto` với ngưỡng đã lưu gần nhất cho tới khi nhận lại cấu hình. Ngưỡng và giới hạn bơm được giữ cả khi mất điện.

## Bật/tắt bơm tay

Đây là lệnh tức thời, không thuộc 8 thông số và không lưu vào cấu hình. Gọi `POST /api/control/manual`:

| Trường | Ý nghĩa | Mặc định | Giới hạn |
| --- | --- | --- | --- |
| `pump` | `true` bật, `false` tắt | bắt buộc | boolean |
| `durationSec` | Số giây chạy khi bật | 5 | 1–15, không quá `maxPumpSec` |

- Muốn bật, trước hết chuyển `mode="manual"` và chờ ESP32 xác nhận `revision`. Lệnh tắt không cần điều kiện này.
- 409 là chưa đủ điều kiện an toàn: thiết bị offline, sai chế độ, số đo đất lỗi hoặc cũ, bơm đang chạy, chưa hết thời gian nghỉ. Thời gian nghỉ backend áp dụng là `soakSec + maxPumpSec`, tính từ lúc bắt đầu lần tưới trước.
- 503 là không kết nối hoặc không gửi được qua MQTT, hoặc database hay dịch vụ xác thực không sẵn sàng.
- 202 là đã xếp lệnh gửi. Tìm `commandId` trong `GET /api/commands`, xem `result.accepted` để biết ESP32 có nhận lệnh không.

## Phần việc của từng bên

**Frontend**

- Trang đăng nhập, trang thiết lập lần đầu và trang quản lý theo luồng ở trên.
- Kiểm tra giới hạn trước khi gửi và vẫn hiển thị lỗi 422 từ backend.
- Chưa cho chọn chế độ `ai`. Nút bơm tay đặt riêng, không nằm trong form cấu hình.

**Backend**

- Luồng này chạy được với API hiện có. Không tăng `revision` ở nơi nào khác ngoài lúc lưu cấu hình, vì frontend dựa vào đó để nhận biết lần đầu.
- Tạo tài khoản trong Supabase và thêm UID vào `OPERATOR_IDS`. Chưa có chức năng tự đăng ký.
- Giữ tên trường, mặc định và giới hạn khớp tài liệu này. Báo frontend và firmware khi thay đổi.

**Không đưa lên giao diện web:** mật khẩu WiFi (nhập trên trang của ESP32), địa chỉ và tài khoản MQTT, khóa Supabase và các số hiệu chuẩn cảm biến trong firmware. Nhóm kỹ thuật cấu hình những phần này khi lắp đặt.

**Hạn chế hiện tại**

- ESP32 không tự tưới cho tới khi nhận cấu hình có `revision > 1`. Nếu firmware được biên dịch thiếu `mqtt_local.h`, bản đó không có WiFi, không có bước thiết lập và tự tưới theo ngưỡng mặc định.
- Địa chỉ broker nằm trong firmware. Laptop chạy broker đổi IP thì nhóm phải tạo lại `mqtt_local.h` và nạp lại, người dùng không tự sửa được.
- Firmware chưa gửi `rain` và `waterLevelOk`, nên API trả `null`. ESP32 vẫn tự chặn bơm khi bồn hết nước, nhưng giao diện chưa có dữ liệu để báo nguyên nhân. Hiển thị `null` là "chưa có dữ liệu", không phải "bình thường".
