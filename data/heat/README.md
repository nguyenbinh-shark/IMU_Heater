# Heat: các chu kỳ sấy 40 °C, giữ 5 giây rồi nguội tự nhiên

Mỗi phiên chạy có thư mục `YYYYMMDD_HHMMSS/` riêng; không ghi đè dữ liệu cũ.

## Quy trình

1. Tắt heater và quạt, đo mức nền IMU cho đến khi có một cửa sổ đủ 60 giây với `max(T)-min(T) <= 0,25 °C`.
2. Đưa IMU lên 40 °C. Bắt đầu đếm giữ khi nhiệt độ báo về đạt ít nhất 39,875 °C và không vượt 40,5 °C.
3. Giữ liên tục trong dải 39,5–40,5 °C ít nhất 5 giây. Ra khỏi dải thì tính lại 5 giây; thời gian thực tế được lưu trong summary.
4. Tắt heater, xác minh PWM = 0. Giữ quạt tắt, board vẫn cấp điện. Chờ đủ cửa sổ 60 giây có dao động <=0,25 °C. Đây là tiêu chí kết thúc nguội theo định nghĩa nhiệt độ phòng của phép đo; độ lệch so với nền trước chu kỳ được lưu riêng, không dùng để loại cửa sổ ổn định.
5. Chỉ khi đã nguội đạt tiêu chí mới đánh dấu chu kỳ hoàn tất. Trung bình cửa sổ nguội cuối trở thành mức nền đo lại cho chu kỳ kế tiếp; vẫn giữ mốc nền đầu phiên để phân tích trôi nhiệt.

“Nhiệt độ phòng” trong dữ liệu là nhiệt độ nền của IMU khi board đang cấp điện. Không có nhiệt kế không khí độc lập. Thời gian nguội có thể phụ thuộc luồng gió, vỏ che và thời gian nung.

## File dữ liệu

- `samples.csv`: mọi lần đọc trong cả phiên, bao gồm nền ban đầu (`cycle=0`), nhiệt độ IMU và MCU, điện áp, PWM, fan, faults, sequence, tick MCU và thời gian PC.
- `cycle_01/` đến `cycle_20/`: CSV từng chu kỳ, sự kiện dạng `events.jsonl`, và `summary.json`. Chu kỳ bị lỗi/dừng giữ nguyên dữ liệu và không được tính là hoàn tất.
- `config.json`: tiêu chí, mô hình khởi động, thời gian chờ tối đa và SHA-256 ELF/script lúc chạy.
- `session.json`: trạng thái phiên, số chu kỳ đã hoàn tất và kết quả từng chu kỳ.
- `progress.json`: mẫu và cửa sổ gần nhất, cập nhật khoảng 15 giây/lần.
- `final_off.json`: trạng thái cuối kiểm tra heater và fan đều tắt.
- `openocd.log`: log kết nối ST-Link.

Các cột thời gian: `tick_ms` là tick của MCU; `session_s` tính từ đầu đo; `phase_s` tính từ đầu nền, đầu gia nhiệt (cả nhãn `heat` và `hold`) hoặc lúc xác minh tắt sấy cho pha `cooldown`. Timer giữ chính xác nằm trong sự kiện và summary. `host_unix_s` là thời gian Unix của PC.

Nhiệt độ IMU: `temp_c`; nhiệt độ nội MCU: `mcu_c`; nguồn: `vbat_v`; PWM heater: `duty_count/10000`. `new_seq=1` chỉ báo sequence của firmware đã đổi so với lần đọc trước, không đảm bảo là mẫu nhiệt mới độc lập vì firmware có fallback theo thời gian khi thanh ghi giữ nguyên.

Lưu khoảng mỗi 0,10 s trong pha sấy và 0,20 s khi nguội/nền, cộng thời gian truyền SWD. Nhiều dòng có cùng nhiệt độ vì BMI088 giữ mẫu; không phải dữ liệu nhiệt độc lập ở 5–10 Hz. Mọi lần đọc đều được ghi và flush vào CSV.

## Chạy / dừng

Trên Windows, mở `run_heat_test.cmd` ở thư mục gốc để chạy đủ 20 lượt và tự phân tích/xuất đồ thị khi hoàn tất. Có thể chạy trực tiếp:

```powershell
python bench/heat_cycles.py --cycles 20
```

Script yêu cầu ST-Link, firmware khớp ELF và nguồn 23–25 V. Script tạm ngăn Windows tự sleep trong khi đo, rồi khôi phục khi kết thúc. Khóa tiến trình và kiểm tra cổng OpenOCD ngăn mở hai lượt điều khiển đồng thời; không tự đóng debugger khác để chiếm board.

Mặc định, pha sấy do PC điều khiển: OPEN 5 % theo giờ PC, rồi PI chậm gửi `DUTY` từ PC. Với firmware 0.2.0 có thể để MCU tự hẹn giờ ([lý do](../../docs/05_on_dinh_nhanh_40C.md#khởi-động-nhanh-trong-firmware-020-chưa-thử-trên-board)):

```powershell
python bench/heat_cycles.py --cycles 20 --firmware-boost                    # margin 0,3 °C
python bench/heat_cycles.py --cycles 3 --firmware-boost --boost-margin 0.15
```

Script gửi `FF 0`, `SP 40`, PI giữ nhiệt (Kp 0,01/K, Ti 20 s) và `BOOST` theo `data/stlink_20261022_115648/first_order_fit.json`, rồi đọc lại RAM để xác nhận. ELF không có `boost.*` thì dừng trước khi sấy. Mỗi chu kỳ chỉ gửi `MODE CTRL`; `heat_plan` trong summary lưu thời gian toàn công suất và u giữ nhiệt mà firmware tính, `start_tick_ms` là tick thật lúc firmware bắt đầu. `config.json` ghi `heat_mode` = 3 và cấu hình `firmware_boost`.

### Điều kiện tự dừng

| Điều kiện | Mã lỗi trong `abort.json` |
|---|---|
| IMU ≥42 °C | `IMU_OVERTEMP` |
| Nhiệt độ nội MCU ≥75 °C | `MCU_OVERTEMP` |
| VCC_IN <23 V / >25 V | `UNDERVOLTAGE` / `OVERVOLTAGE` |
| Số đo NaN/Inf, thiếu nhiệt độ, lỗi đọc cảm biến | `INVALID_MEASUREMENT` / `SENSOR_ERROR` |
| Firmware báo fault | `FIRMWARE_FAULT` |
| MCU reset, tick không tăng hoặc khoảng đọc >2,5 s | `MCU_TIMING` |
| Sequence nhiệt độ không đổi >3 s | `STALE_TELEMETRY` |
| PWM heater vượt 5%, fan bật bất thường, sai chế độ | `PWM_LIMIT` / `UNEXPECTED_FAN` / `UNEXPECTED_MODE` |
| Heater vẫn hoạt động trong pha nguội | `HEATER_NOT_OFF` |
| Mất kết nối, lỗi ghi file dữ liệu, vượt thời gian chờ hoặc yêu cầu STOP | Dừng với loại lỗi tương ứng |

File JSON được ghi qua file `.tmp` rồi thay thế, thử lại tối đa 10 lần cách nhau 50 ms nếu Windows báo file đích đang bị giữ. `progress.json` chỉ để xem nhanh: ghi lỗi thì in `PROGRESS_WRITE_FAILED` và chạy tiếp, không dừng phiên.

Khi dừng, khối `finally` gửi `MODE IDLE`, tắt fan và đọc lại PWM. `final_off.json` ghi trạng thái xác minh; nếu không xác minh được thì ghi `shutdown_error.txt`. `abort.json` lưu nguyên nhân và mẫu cuối, giữ nguyên CSV đã đo, không tự retry hay tự xóa lỗi. Khi hoàn tất đủ 20 lượt, cũng tắt và xác minh đầu ra trước khi phân tích.

Nếu PC mất kết nối hoàn toàn, firmware hiện có tự chuyển IDLE khi quá khoảng 5 giây không nhận lệnh; ngưỡng quá nhiệt độc lập trong firmware hiện là 60 °C. **Ngưỡng 42 °C và giới hạn 23–25 V là bảo vệ của script trên PC**, phụ thuộc số đo và liên lạc. Script tắt PWM heater, không cắt được nguồn ngoài 24 V. Firmware chỉ có số đo điện áp VCC_IN, chưa có dòng điện, nên đây **không phải bảo vệ quá dòng/chập**; chức năng đó cần giới hạn dòng/bảo vệ của bộ nguồn. ADC điện áp dùng hệ số hiện tại, chưa hiệu chuẩn bằng đồng hồ ngoài trong phiên này.

Các kiểm thử `tests/test_heat_safety.py` dùng dữ liệu và kết nối giả lập để kiểm tra ngưỡng, đường ngắt đầu ra và khóa phiên; không cố tình gây quá nhiệt/quá áp trên mạch thật. Bản runner đang chạy trong phiên `20261022_133418` được giữ nguyên tại `heat_cycles_used.py`: đã có ngắt IMU 42 °C, nguồn 23–25 V, lỗi cảm biến/liên lạc và timeout; bổ sung MCU 75 °C, mã lỗi có cấu trúc và khóa khởi chạy áp dụng cho các phiên chạy bằng bản script mới.

Muốn dừng có kiểm soát, tạo file rỗng tên `STOP` trong thư mục phiên đang chạy. Script gửi IDLE, xác minh heater/quạt tắt và lưu trạng thái interrupted. Không tự nối tiếp phiên bị gián đoạn hay ghi đè dữ liệu.

## Kiểm tra và đồ thị sau khi hoàn tất

```powershell
python bench/analyze_heat_cycles.py data/heat/YYYYMMDD_HHMMSS
```

Script đối chiếu CSV tổng với CSV từng chu kỳ, dựng lại timer giữ và cửa sổ ổn định từ mẫu thô, kiểm tra nguồn/PWM/faults và trạng thái tắt cuối. Xuất `cycle_summary.csv`, `metrics.json`, `temperature_all_cycles.png`, `cycle_comparison.png` và `SHA256SUMS.txt`.

Phiên `20261022_132631` là lượt kiểm tra đã dừng có kiểm soát để bỏ điều kiện phụ về sát nền cũ; toàn bộ dữ liệu vẫn được giữ, không tính vào bộ 20 lượt. Phiên `20261022_133418` chạy tiêu chí ổn định 60 giây thống nhất, nhưng dừng lúc 14:02:00 sau **11/20 chu kỳ hoàn tất**, đang nguội ở chu kỳ 12. Lỗi: `PermissionError` khi thay `progress.json.tmp` thành `progress.json`, tức file đích bị tiến trình khác giữ tạm thời; không phải lỗi phần cứng hay ngưỡng an toàn. Heater và quạt đã tắt và được xác minh (`final_off.json`: mode 0, PWM 0, fan 0). Bản runner cũ của phiên này không ghi `abort.json`; nguyên nhân nằm trong `session.json`. Script hiện tại đã sửa lỗi này; cần chạy phiên mới để có đủ 20 lượt.
