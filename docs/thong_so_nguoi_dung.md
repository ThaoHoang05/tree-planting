# Thông số cho người dùng config

[Tổng quan](README.md) · [Chạy và kiểm thử](chay_va_kiem_thu.md) · [API và giao thức MQTT](../backend/README.md)

Người dùng chỉnh 8 thông số qua API. ESP32 nhận qua MQTT, không cần nạp lại firmware. Nguồn kiểm tra dữ liệu là [models.py](../backend/models.py). Khi đổi giới hạn, sửa cả `applyConfig()` trong [irrigation_mqtt.h](../firmware/watering_esp32/tree_watering_esp32/irrigation_mqtt.h) và tài liệu này.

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

ESP32 tắt bơm đang chạy mỗi khi áp dụng cấu hình mới. Khi mất kết nối, thiết bị chạy chế độ `auto` cho tới khi nhận lại cấu hình.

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

- Form cho 8 thông số, kiểm tra giới hạn trước khi gửi và vẫn hiển thị lỗi 422 từ backend.
- Sau khi lưu, hiện "đang chờ thiết bị" cho tới khi `revision` khớp.
- Chưa cho chọn chế độ `ai`. Nút bơm tay đặt riêng, không nằm trong form cấu hình.

**Backend**

- Giữ tên trường, mặc định và giới hạn khớp tài liệu này. Báo frontend và firmware khi thay đổi.

**Không đưa lên giao diện người dùng:** WiFi, tài khoản MQTT, khóa Supabase và các số hiệu chuẩn cảm biến trong firmware. Nhóm kỹ thuật cấu hình những phần này khi lắp đặt.

**Hạn chế hiện tại:** firmware chưa gửi `rain` và `waterLevelOk`, nên API trả `null`. ESP32 vẫn tự chặn bơm khi bồn hết nước, nhưng giao diện chưa có dữ liệu để báo nguyên nhân. Hiển thị `null` là "chưa có dữ liệu", không phải "bình thường".
