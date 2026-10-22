# Đo thời gian nguội tự nhiên từ 40 °C

Đã chạy trên board DM-MC02 ngày 22/10/2026, nguồn đo được 24,064–24,090 V. Quạt được giữ tắt; board vẫn cấp điện và đọc cảm biến liên tục. Không thay firmware trong phép thử này.

## Quy ước và quy trình

- Mốc nền: nhiệt độ BMI088 khi tắt sấy, có cửa sổ ít nhất 60 s với `max(T)-min(T) <= 0,25 °C`.
- Mốc nền đo được: **33,787 °C**, khoảng 33,625–33,875 °C trong 60,480 s.
- Gia nhiệt đến 40 °C, giữ trong dải 39,5–40,5 °C ít nhất 30 s. Cửa sổ giữ trước khi tắt dài 30,127 s, trung bình 40,066 °C.
- Tắt sấy lúc nhiệt độ BMI088 là **40,000 °C**, xác minh `MODE IDLE`, PWM = 0. Sai khác giữa tick ngay trước lệnh và tick xác minh tắt là 0,087 s; các mốc dưới đây tính từ tick xác minh tắt.
- Tiêu chí chính theo yêu cầu: một cửa sổ đủ 60 s có độ dao động không quá 0,25 °C.
- Kiểm tra bổ sung chặt hơn: cả cửa sổ ổn định nằm trong ±0,25 °C quanh mức nền ban đầu.

Đây là nhiệt độ nền của IMU trên board đang cấp điện, **không phải phép đo nhiệt độ không khí bằng nhiệt kế độc lập**. Kết luận nguội căn cứ vào BMI088; nhiệt độ nội MCU được ghi kèm nhưng không dùng làm điều kiện dừng.

## Kết quả

| Mốc | Thời gian sau tắt sấy |
|---|---:|
| Lần đầu nhiệt độ ≤39 °C | 4,2 s |
| Lần đầu nhiệt độ ≤38 °C | 6,9 s |
| Lần đầu nhiệt độ ≤37 °C | 10,6 s |
| Lần đầu nhiệt độ ≤36 °C | 16,9 s |
| Lần đầu nhiệt độ ≤35 °C | 27,5 s |
| Lần đầu nhiệt độ ≤34,5 °C | 38,6 s |
| Lần đầu nhiệt độ ≤34 °C / vào dải nền ±0,25 °C | 60,4 s |
| Xác nhận cửa sổ ổn định 60 s đầu tiên | **123,4 s ≈ 2 phút 3 giây** |
| Xác nhận cả cửa sổ ổn định nằm gần nền ±0,25 °C | **188,5 s ≈ 3 phút 9 giây** |

Cửa sổ ổn định đầu tiên kéo dài từ giây **63,005 đến 123,382**: nhiệt độ 33,875–34,125 °C, trung bình 34,027 °C. Như vậy, nhìn lại dữ liệu, đoạn ổn định bắt đầu khoảng giây 63; hệ thống chỉ xác nhận được sau khi quan sát thêm đủ một phút. Việc đi vào dải lần đầu ở giây 60,4 không đồng nghĩa sẽ ở lại liên tục.

Cửa sổ đáp ứng cả điều kiện so với nền kéo dài từ giây **128,154 đến 188,518**: nhiệt độ 33,750–34,000 °C, trung bình 33,968 °C, cao hơn nền ban đầu khoảng 0,182 °C. Khi đạt điều kiện, dừng ghi và kiểm tra lại heater/quạt đều bằng 0.

Tổng cộng 723 dòng CSV, trong đó 356 dòng ở pha nguội. Không ghi nhận lỗi cảm biến, lỗi SPI hay mất tick. Nhiệt độ nội MCU trong pha nguội khoảng 33,24–34,86 °C. Nhiều lần đọc có cùng mẫu nhiệt độ BMI088; các thời gian là mốc quan sát từ thanh ghi cảm biến, không phải phép đo nhiệt độ liên tục độc lập.

Đây là một lần thử với khoảng 30 s giữ gần 40 °C, board vẫn cấp điện, không quạt chủ động. Thời gian nguội có thể thay đổi nếu sấy lâu hơn, thay luồng gió, vỏ che hoặc nhiệt độ môi trường.

## Dữ liệu và công cụ

- [Đồ thị nguội](../data/cooldown_20261022_131137/cooldown_response.png)
- [CSV](../data/cooldown_20261022_131137/samples.csv)
- [Kết quả và các cửa sổ thời gian](../data/cooldown_20261022_131137/summary.json)
- [Các mốc nhiệt độ](../data/cooldown_20261022_131137/metrics.json)
- [Xác minh tắt heater và quạt](../data/cooldown_20261022_131137/final_off.json)

```powershell
# Thử trên phần cứng: cần ST-Link, nguồn 23–25 V và firmware rig khớp ELF.
python bench/cooldown_trial.py

# Phân tích lại, không truy cập phần cứng.
python bench/analyze_cooldown.py data/cooldown_20261022_131137
```

Script phân tích đã kiểm tra lại tiêu chí trực tiếp từ CSV, đối chiếu thời gian với summary, kiểm tra heater/quạt bằng 0 suốt pha nguội và trong bản ghi cuối. Kiểm tra cửa sổ cũng xác nhận không chấp nhận khi chưa đủ 60 s và loại mẫu nóng cũ đúng khi nó ra khỏi cửa sổ.
