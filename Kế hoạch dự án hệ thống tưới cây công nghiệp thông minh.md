# Kế hoạch dự án hệ thống tưới cây công nghiệp thông minh

Dec 12, 2026 · @ThaoHoang

## Tổng quan

Nhóm sẽ làm một mô hình tưới tự động cho cây công nghiệp (ví dụ một chậu cà phê hoặc hồ tiêu), dùng ESP32-S3 làm bộ điều khiển và điều khiển qua web dashboard tự làm. Mục tiêu là demo được trọn vẹn 4 chế độ tưới và 3 tính năng AI khi nộp project môn học.

**Mục tiêu khi nộp**

- Bơm tự bật/tắt theo 4 chế độ: hẹn giờ, theo cảm biến, thủ công trên web, AI tự quyết.
- Web dashboard hiển thị số liệu thời gian thực, biểu đồ lịch sử và nút điều khiển.
- Có dự báo thời tiết: sắp mưa thì hoãn tưới.
- 3 tính năng AI: dự đoán lượng nước cần tưới, phát hiện bất thường, nhận diện bệnh trên lá.
- Mạch hàn trên board đồng (PCB tự mua, tự hàn), không dùng dây cắm testboard khi demo.

**Giả định (cần chốt lại)**

- Hạn nộp: khoảng 25–26/12/2026, tức còn 2 tuần. Nếu hạn thật muộn hơn, phần AI nhận diện bệnh lá có thể làm kỹ hơn.
- Nhóm có 3 người, đã quen ESP32 và STM32, chưa vẽ PCB nhưng tự hàn được.
- Ngân sách mua thêm trên 1 triệu đồng.

## Kiến trúc hệ thống

&#91;embedded content: kiến trúc hệ thống · 3 tầng\]

ESP32-S3 đọc cảm biến, điều khiển bơm và đồng bộ qua Firebase. Web dashboard và phần AI chỉ đọc, ghi Firebase nên không phụ thuộc nhau.

**4 chế độ tưới** (chọn trên web)

1. **Hẹn giờ:** tưới theo giờ và số giây đã cài, ví dụ 6h và 17h.
2. **Cảm biến:** độ ẩm đất dưới ngưỡng thì bơm, đủ ngưỡng thì tắt; trời đang mưa thì bỏ qua.
3. **Thủ công:** bật tắt bơm từ web, có giới hạn thời gian chạy tối đa để không ngập.
4. **AI tự quyết:** AI tính thời điểm và lượng nước từ cảm biến cùng dự báo thời tiết, sắp mưa thì hoãn.

Ở mọi chế độ, bơm luôn bị chặn khi bồn hết nước. Nếu mất WiFi, ESP32 tự chuyển về chế độ cảm biến.

## Linh kiện

Nhóm đã có phần lớn linh kiện chính. Cần mua thêm chủ yếu là nguồn, cảm biến môi trường và vật tư lắp mô hình.

**Đã có**

| Linh kiện | Vai trò | Lưu ý |
| --- | --- | --- |
| ESP32-S3 | Bộ điều khiển trung tâm, WiFi | Cảm biến analog cắm vào chân ADC1 (GPIO1–10). ADC2 không đọc được khi đang bật WiFi. Dùng nguồn riêng (cáp USB), nối chung GND với HW-131. |
| Relay HL-52S (2 kênh, 5V) | Bật/tắt bơm, dư 1 kênh cho van hoặc đèn | Kích mức thấp. VCC và JD-VCC lấy 5V từ HW-131, chân IN nối GPIO của ESP32. |
| HW-131 | Nguồn riêng cho bơm và relay | Module nguồn breadboard, không nhận điện AC 220V. Nên cấp qua cổng USB 5V (sạc 5V 2A) hoặc adapter 7–9V; adapter 12V làm IC ổn áp AMS1117 quá nóng. Đủ tải cho bơm mini và relay. |
| Cảm biến độ ẩm đất điện dung v1.2 | Đầu vào chính của chế độ cảm biến | Đúng loại nên dùng, không bị ăn mòn. Cấp 3.3V để tín hiệu AOUT không vượt dải đo ADC của ESP32. Cần hiệu chuẩn: ghi giá trị khi khô ngoài không khí và khi cắm trong cốc nước, rồi quy ra 0–100%. |
| Bơm chìm mini (loại thường chạy 3–5V) | Bơm nước | Phải đặt chìm trong nước, chạy khô dễ cháy. Cấp 5V từ HW-131 qua relay. Gắn tụ 470–1000 µF ở hai đầu nguồn và diode 1N4007 song song ngược chiều với bơm. Đủ lưu lượng cho 1–2 chậu mô hình. |
| Cảm biến ánh sáng | Đo nắng | Nếu là quang trở (LDR) thì chỉ đo tương đối; BH1750 đo ra lux. |
| DHT11 (module 3 chân) | Đo nhiệt độ, độ ẩm không khí cho AI dự đoán lượng nước | Đủ dùng cho project: độ ẩm 20–90%, sai số khoảng ±2°C, đọc tối đa 1 lần/giây. Module đã có sẵn điện trở kéo lên, nối chân S vào 1 GPIO bất kỳ. |

**Cần mua thêm** (giá ước tính, tham khảo)

| Linh kiện | Mục đích | Giá ước tính |
| --- | --- | --- |
| Cục sạc 5V 2A + cáp USB cho HW-131 (hoặc adapter 7–9V) | Nguồn cho bơm và relay; ESP32 cắm USB riêng | 40.000–80.000đ (bỏ qua nếu tận dụng sạc điện thoại) |
| (Tùy chọn) Nâng DHT11 lên DHT22 hoặc SHT31 | Số liệu chính xác hơn cho AI | 60.000–120.000đ |
| Cảm biến mưa | Có mưa thì không tưới | 15.000–25.000đ |
| Cảm biến mực nước (phao hoặc siêu âm) | Báo hết nước, tránh bơm chạy khô | 20.000–60.000đ |
| (Tùy chọn) Thêm 1 cảm biến độ ẩm đất điện dung v1.2 | Đo chậu thứ hai hoặc để dự phòng | 30.000–50.000đ/cái |
| Board đồng, terminal block, header, dây, thiếc, tụ 1000 µF, diode 1N4007 | Hàn mạch chính | 80.000–150.000đ |
| Ống, đầu tưới nhỏ giọt, bồn nước, chậu, đất, cây giống | Mô hình | 150.000–300.000đ |
| Module ESP32-CAM hoặc camera OV2640 (tùy chọn) | Chụp lá cho AI nhận diện bệnh | 120.000–180.000đ |

Phần bắt buộc (nguồn 5V, cảm biến mưa, mực nước, board hàn, vật tư mô hình) khoảng 300.000–620.000đ; cộng các món tùy chọn vẫn dưới 1 triệu. Có thể bỏ camera nếu chụp lá bằng điện thoại.

## Phần AI

Với 2 tuần, mỗi tính năng AI đi theo hướng "công thức có cơ sở + mô hình học từ dữ liệu". Nhờ vậy tính năng vẫn chạy được khi dữ liệu tự thu còn ít. Phần AI 1 và 2 chạy bằng Python trên laptop, đọc và ghi qua Firebase; phần AI 3 chạy ngay trên web.

**1. Dự đoán lượng nước cần tưới**

- Cơ sở: lấy lượng bốc hơi chuẩn ET0 (theo FAO-56) và lượng mưa dự báo từ API miễn phí Open-Meteo, không cần key.
- Nhu cầu nước của cây = ET0 × hệ số cây trồng Kc × diện tích chậu − mưa dự báo. Kc của cà phê khoảng 0,9–1,05 theo FAO-56.
- Phần học máy: thu dữ liệu cảm biến mỗi 5 phút từ ngày 3, huấn luyện hồi quy tuyến tính hoặc Random Forest (scikit-learn) dự đoán tốc độ giảm độ ẩm đất từ nhiệt độ, độ ẩm không khí và ánh sáng.
- Kết quả: hệ thống tính ra thời điểm tưới và số giây bơm, hiển thị trên web kèm lý do (ví dụ: "Hoãn tưới vì 15h có mưa 6 mm").

**2. Phát hiện bất thường**

- Bơm chạy mà độ ẩm đất không tăng sau một khoảng thời gian: cảnh báo hết nước, tắc ống hoặc rò nước.
- Giá trị cảm biến đứng yên quá lâu hoặc nhảy vọt: cảnh báo cảm biến hỏng hoặc lỏng dây.
- Cách làm: luật đơn giản cho các lỗi rõ ràng, cộng Isolation Forest (scikit-learn) học trên dữ liệu bình thường để bắt ca lạ. Khi demo, rút cảm biến hoặc nhấc ống ra khỏi bồn để giám khảo thấy cảnh báo hiện lên.

**3. Nhận diện bệnh trên lá**

- Dữ liệu: bộ ảnh lá cà phê công khai trên Kaggle (có các lớp lá khỏe, gỉ sắt, đốm lá…), chọn 3–4 lớp, mỗi lớp vài trăm ảnh.
- Huấn luyện bằng Teachable Machine (không cần code) hoặc Edge Impulse, xuất ra TensorFlow.js.
- Trên web dashboard có nút tải ảnh hoặc chụp từ điện thoại, mô hình chạy ngay trong trình duyệt và trả về tên bệnh kèm % tin cậy.
- Nâng cao (nếu kịp): camera gắn ESP32 tự chụp lá mỗi ngày và gửi lên web.

## Phân công nhóm

Mỗi người phụ trách một lớp của hệ thống để làm song song từ ngày đầu. Ba bên thống nhất cấu trúc dữ liệu trên Firebase ngay ngày 1, nên không phải chờ nhau. Nếu nhóm có thêm người thứ 4, người đó nhận phần AI nhận diện bệnh lá và làm báo cáo, slide.

| Vai trò | Phụ trách | Thành viên |
| --- | --- | --- |
| Phần cứng | Đi dây, hàn mạch trên board đồng, nguồn, lắp mô hình bồn, ống, chậu | (điền tên) |
| Firmware ESP32-S3 | Đọc cảm biến, điều khiển relay, 4 chế độ tưới, gửi và nhận dữ liệu qua Firebase, chế độ an toàn khi mất WiFi | (điền tên) |
| Web và AI | Web dashboard (HTML/JS + Firebase), API thời tiết, 3 tính năng AI, báo cáo và slide | (điền tên) |

Cả nhóm cùng làm 3 việc: chốt sơ đồ đấu nối, ghép nối tích hợp và tập demo.

## Tiến độ theo ngày

Mốc quan trọng nhất là bắt đầu thu dữ liệu cảm biến từ ngày 16/12. AI cần ít nhất 5–7 ngày dữ liệu liên tục. Nếu hạn nộp khác 26/12, giữ nguyên thứ tự các giai đoạn và giãn ngày ra.

**12–13/12 · Chuẩn bị**

- [ ] Chốt hạn nộp và tiêu chí chấm với giảng viên
- [ ] Chụp ảnh linh kiện chưa rõ loại, chốt danh sách mua và đặt hàng ngay (Phần cứng)
- [ ] Vẽ sơ đồ đấu nối và bảng phân chân ESP32-S3 (cả nhóm)
- [ ] Tạo project Firebase, thống nhất cấu trúc dữ liệu (Web và AI + Firmware)

**14–17/12 · Làm từng phần trên testboard**

- [ ] Đọc được tất cả cảm biến, bật tắt relay, chế độ hẹn giờ và cảm biến (Firmware)
- [ ] ESP32 đẩy dữ liệu lên Firebase mỗi 5 phút, bắt đầu thu dữ liệu từ 16/12 (Firmware)
- [ ] Khung web dashboard: số liệu trực tiếp, nút bật tắt bơm, chọn chế độ (Web và AI)
- [ ] Tải bộ ảnh lá cà phê, huấn luyện mô hình nhận diện bệnh (Web và AI)
- [ ] Mua đủ linh kiện, lắp thử bồn, ống, bơm (Phần cứng)

**18–20/12 · Hàn mạch và làm AI**

- [ ] Hàn mạch chính trên board đồng, kiểm tra nguồn trước khi cắm ESP32 (Phần cứng)
- [ ] Ghép API thời tiết, AI dự đoán lượng nước và phát hiện bất thường (Web và AI)
- [ ] Chế độ AI tự quyết và chế độ an toàn khi mất WiFi (Firmware)
- [ ] Biểu đồ lịch sử và trang nhận diện bệnh lá trên web (Web và AI)

**21–23/12 · Tích hợp và chạy thử**

- [ ] Lắp mạch hàn vào mô hình hoàn chỉnh (cả nhóm)
- [ ] Chạy liên tục 24 giờ, ghi lại lỗi và sửa (cả nhóm)
- [ ] Thử từng kịch bản demo: 4 chế độ, cảnh báo bất thường, nhận diện lá (cả nhóm)

**24–26/12 · Hoàn thiện và nộp**

- [ ] Viết báo cáo: sơ đồ hệ thống, sơ đồ mạch, kết quả đo, kết quả AI, hướng phát triển
- [ ] Làm slide và quay video demo dự phòng
- [ ] Tập thuyết trình, chia phần nói cho 3 người
- [ ] Nộp project

## Rủi ro và việc cần làm ngay

Rủi ro lớn nhất là thiếu thời gian thu dữ liệu cho AI và hệ thống lỗi ngay lúc demo. Mỗi rủi ro đều có sẵn phương án dự phòng.

| Rủi ro | Phương án dự phòng |
| --- | --- |
| Dữ liệu tự thu quá ít, mô hình học máy kém | Dùng công thức FAO-56 làm nền, nêu rõ trong báo cáo là mô hình sẽ tốt hơn khi có thêm dữ liệu |
| Mất WiFi lúc demo | ESP32 tự chuyển về chế độ cảm biến; mang theo điện thoại phát WiFi riêng |
| Bơm chạy khô hoặc ESP32 reset khi bơm khởi động | Cảm biến mực nước chặn bơm; ESP32 dùng nguồn riêng, bơm có tụ lọc và diode |
| Nước văng vào mạch | Đặt mạch trong hộp nhựa, đi dây nước ở phía dưới mạch |
| Mạch hàn lỗi sát ngày nộp | Giữ nguyên bản testboard chạy được làm dự phòng; quay video demo từ ngày 23/12 |

**Sản phẩm nộp:** mô hình chạy thật, web dashboard, báo cáo, slide, video demo dự phòng.

**Việc cần làm ngay hôm nay và ngày mai**

- [ ] Hỏi giảng viên hạn nộp chính xác và tiêu chí chấm
- [ ] Đặt mua cảm biến mưa, cảm biến mực nước, board đồng
- [ ] Thử bơm bằng nguồn 5V (trong nước) và thử đọc DHT11, cảm biến độ ẩm đất trên ESP32-S3
- [ ] Điền tên thành viên vào bảng phân công
