# Thử mục tiêu 40 °C ±0,5 °C trong 5 giây

Ngày 22/10/2026, đã thử trên board DM-MC02 thực, dùng nguồn ngoài đo được khoảng 24,07 V. Nhiệt độ BMI088 lúc bắt đầu là **33,0 °C**.

## Kết quả

| Chỉ tiêu | Đo được |
|---|---|
| Lần đầu vào dải 39,5–40,5 °C | 3,777 s từ lệnh bật sấy |
| Thời gian ổn định quan sát được | 3,777 s; sau đó không có mẫu nào ra khỏi dải đến hết giây 90 |
| Thời gian liên tục trong dải | 86,252 s |
| Nhiệt độ cao nhất | 40,5 °C |
| Khoảng nhiệt độ trong 30 s cuối pha điều khiển | 40,125–40,375 °C |
| Lỗi firmware/cảm biến | Không ghi nhận |
| Sau thử | IDLE, PWM = 0; đã xác minh qua ST-Link |

**Lần thử này đạt mục tiêu dưới 5 giây.** Kết quả áp dụng cho cửa sổ đo và điều kiện nêu trên; chưa chứng minh thời gian ngắn nhất tuyệt đối, khả năng lặp lại ở mọi nhiệt độ ban đầu/luồng gió/điện áp, hay độ chính xác so với nhiệt kế độc lập. Thời gian lấy theo các lần đọc thanh ghi nhiệt BMI088, không phải phép đo liên tục từ nhiệt kế ngoài. Nhiều dòng log có cùng giá trị do cảm biến giữ mẫu.

## Cách điều khiển trong lần thử

1. Dùng đường nhiệt bật 1% trước đó để khớp mô hình bậc nhất có trễ: mức tăng tĩnh khoảng 9,05 °C trên 1% duty, hằng số thời gian 14,95 s, trễ hiệu dụng 1,27 s, RMSE 0,121 °C. Trễ này gộp cả cảm biến và cách lấy mẫu, không tách riêng trễ vật lý.
2. Từ baseline 33 °C, tính xung 5% dài khoảng 2,51 s. Thực tế PC gửi lệnh chuyển sang giữ nhiệt ở khoảng 2,594 s.
3. Hạ duty về khoảng 0,773%; sau giây 7, dùng hiệu chỉnh PI chậm quanh duty giữ nhiệt. Duty quan sát lúc giữ khoảng 0,74–0,79%.
4. Giới hạn thử: nhiệt độ đo được từ 42 °C thì dừng, nguồn phải nằm trong 23–25 V, heartbeat và bảo vệ firmware giữ nguyên. Kết thúc ở 90 s thì tắt sấy.

Thuật toán của lần thử chạy trên **PC qua ST-Link**, đưa lệnh vào bộ xử lý lệnh hiện có. Firmware không được thay đổi trong lần thử nhanh; chỉ các lệnh thời gian chạy được gửi từ PC.

## Khởi động nhanh trong firmware (0.2.0, chưa thử trên board)

Trong 12 chu kỳ của phiên `data/heat/20261022_133418`, pha 5 % do PC hẹn giờ kéo dài hơn kế hoạch 0–0,13 s. Đỉnh luôn ≥40,375 °C, kể cả chu kỳ 1 hẹn đúng giờ, nên mô hình bậc nhất lệch khoảng +0,4 K. Thêm 0,1 s trễ là thêm khoảng 0,3 K: 3/12 chu kỳ lên 40,625 °C, ra khỏi dải và phải đếm lại thời gian giữ (7–10 s thay vì 3,4–4,9 s).

Firmware 0.2.0 có lệnh `BOOST` ([giao thức](02_giao_thuc_uart.md#khởi-động-nhanh-boost)): MCU tự hẹn giờ pha toàn công suất theo tick 1 ms, nhắm thấp hơn điểm đặt một khoảng `margin` (mặc định 0,3 K), giữ u theo mô hình 5 s, rồi giao cho PI chậm đã nạp sẵn. PC chỉ cần gửi heartbeat.

Đã kiểm tra offline, chưa chạy trên board:
- Build không cảnh báo.
- `tests/test_boost_c.py` chạy chính mã C trên mô hình bậc nhất đo được, có trễ và lượng tử hóa cảm biến. Từ nền 33–34,7 °C vào dải ±0,5 °C trong ≤5 s, không vượt 40,5 °C; từ 25 °C cần khoảng 8 s vì công suất trần 5 %.
- `tests/test_heat_cycles_offline.py` chạy trọn `heat_cycles.py --firmware-boost` trên board giả.

Trên mô hình lý tưởng, margin 0,3 K làm số đo chạm 39,875 °C (mốc bắt đầu đếm giữ của `heat_cycles`) sau khoảng 10 s. Margin chỉ có lợi nếu board thật vọt lên như chu kỳ 1. Cần chạy vài chu kỳ rồi chỉnh `--boost-margin`.

## Dữ liệu và chạy lại

- [Đồ thị](../data/fast_settle_20261022_120153/fast_settling.png)
- [Dữ liệu CSV](../data/fast_settle_20261022_120153/samples.csv)
- [Thông số thử](../data/fast_settle_20261022_120153/config.json)
- [Kết quả định lượng](../data/fast_settle_20261022_120153/summary.json)
- [Trạng thái tắt sấy cuối cùng](../data/fast_settle_20261022_120153/final_off.json)

Script `python bench/fast_settle_trial.py` thực hiện thử có bật sấy, yêu cầu nguồn 23–25 V và board đã nguội, baseline ổn định trong khoảng 29–34 °C. Script phụ thuộc mô hình tại `data/stlink_20261022_115648/first_order_fit.json`; dữ liệu này là nhận dạng sơ bộ từ một lần bật 1%, không phải bộ thông số vật lý đã hiệu chuẩn đầy đủ.
