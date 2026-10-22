# Kiểm tra board ngày 22/10/2026

## Kết quả đọc cảm biến ban đầu, chỉ cấp USB

- ST-Link đọc được device ID `0x483`, revision Z, flash 1 MiB; nguồn logic khoảng 3,2 V.
- Firmware thử nghiệm được nạp bằng STM32CubeProgrammer và verify thành công. Không sao lưu firmware cũ theo yêu cầu người dùng.
- BMI088 đọc khoảng 32–33 °C; `have_temp=1`, `temp_fail=0`, `faults=0`; tick và bộ đếm mẫu tiếp tục tăng.
- Nhiệt độ nội MCU sau sửa khoảng 32,4–33,2 °C. Đây là giá trị từ ADC với giả định Vref 3,3 V, chưa đối chiếu nhiệt kế.
- VCC_IN khoảng 4,05–4,06 V; chưa có điều kiện xác nhận nguồn 24 V cho điện trở sấy.
- Chưa bật gia nhiệt; kết thúc ở `MODE IDLE`, `TIM3_CCR4=0`.
- Chưa kết luận MOSFET, điện trở sấy hoặc khả năng giữ nhiệt hoạt động tốt.

## Thử gia nhiệt sau khi cấp nguồn ngoài

Đã hoàn thành thử bật/tắt sấy thực tế qua ST-Link. VCC_IN đo được khoảng 24,06 V, duty yêu cầu và thanh ghi PWM đều bằng 1% (`TIM3_CCR4=100`, chu kỳ 10000 counts).

| Giai đoạn | Kết quả |
|---|---|
| Trước bật sấy | BMI088 khoảng 31,9 °C, PWM = 0 |
| Bật sấy 1% | Sau khoảng 33 s, nhiệt độ đạt 39,875 °C; script dừng pha sấy tại ngưỡng tăng 8 °C đã đặt |
| Ngay sau tắt | Nhiệt độ đạt đỉnh ghi nhận 40,0 °C rồi giảm |
| Sau khoảng 20 s tắt | Khoảng 34,3 °C |
| Kết thúc | MODE IDLE, PWM = 0, faults = 0, temp_fail = 0 |

Kết luận: đã xác nhận đường đọc nhiệt độ BMI088 và chức năng bật/tắt gia nhiệt hoạt động trong lần thử này. Chưa đo dòng/công suất điện trở, dạng sóng PWM bằng oscilloscope, độ chính xác nhiệt độ bằng nhiệt kế độc lập, khả năng giữ nhiệt vòng kín hoặc các bài E1–E4. Lần thử không kích hoạt kiểm tra bảo vệ quá nhiệt 60 °C hay mất heartbeat.

Dữ liệu: [samples.csv](../data/stlink_20261022_115648/samples.csv), [summary.json](../data/stlink_20261022_115648/summary.json), [đồ thị nhiệt độ](../data/stlink_20261022_115648/temperature_response.png). Pha sấy dự kiến tối đa 60 s nhưng được kết thúc sớm theo ngưỡng tăng nhiệt; không phải lần giữ nhiệt 60 s.

Firmware này vẫn dùng USART1; USB-C không cung cấp telemetry của rig. Lần thử sử dụng SWD để đọc RAM khi CPU đang chạy và đưa lệnh qua hàng đợi của bộ xử lý lệnh UART có sẵn.

## Sửa phép đổi nhiệt độ MCU

`firmware/App/hw.c` trước đây nhân mẫu ADC3 12-bit với 16 trước khi đối chiếu hệ số hiệu chuẩn. Trên chip này, đọc trực tiếp được `TS_CAL1=769`, `TS_CAL2=1016`, mẫu ADC3 khoảng 778. Hệ số nhân sai làm kết quả lên khoảng 4752 °C.

Đã bỏ hệ số nhân 16; build, nạp lại, verify và đọc trên board cho kết quả khoảng 33 °C. Vấn đề thang hiệu chuẩn 12-bit của H723 cũng được ghi nhận trong [trao đổi kỹ thuật trên ST Community, có phản hồi của ST](https://community.st.com/stm32-mcus-embedded-software-32/is-there-a-typo-in-temperature-and-vref-analog-conversion-macros-defined-for-stm32h723-hal-158036).

## Chạy lại qua ST-Link

```powershell
# Kiểm tra cảm biến và giữ heater tắt
python bench/stlink_smoke.py --seconds 15

# Chỉ sau khi đã cấp và xác nhận nguồn ngoài đúng cấu hình mạch
python bench/stlink_smoke.py --heat --duty 0.01 --seconds 60
```

Script cần `pyelftools` và OpenOCD tại `~/.platformio/packages/tool-openocd`. Đóng công cụ khác đang giữ ST-Link trước khi chạy. Script so nội dung các section flash với ELF trước mọi thao tác ghi RAM; không dùng để đọc firmware khác.

Các pha: baseline 10 s, thử với thời gian chỉ định, rồi tắt sấy và quan sát nguội 20 s khi dùng `--heat`. Bản thử giới hạn duty tối đa 3%, yêu cầu VCC_IN đo được 12–26 V, dừng pha sấy khi tăng 8 °C hoặc đạt 45 °C. Lệnh heartbeat giữ cơ chế timeout 5 s của firmware hoạt động. Mỗi mẫu kiểm tra tick, lỗi cảm biến, mode và giá trị PWM; kết thúc gửi IDLE và kiểm tra PWM bằng 0.

Log OpenOCD, CSV và summary JSON nằm trong `data/stlink_*/`. Firmware thử nghiệm còn trên board, khởi động ở IDLE; muốn dùng lại robot cần nạp firmware robot.
