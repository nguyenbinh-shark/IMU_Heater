# 10. E3a: kế hoạch phân tích định trước (23/10/2026)

Viết khoảng 13:50 ngày 23/10/2026, sau khi bắt đầu phiên E3a (13:46) và **trước khi xem bất kỳ
số đo E3a nào**. Mọi thay đổi về sau phải ghi ngày và lý do ở cuối file, kết quả theo kế hoạch này vẫn được
báo cáo.

## Thí nghiệm

- Plan: `bench/plans/E3a_4fam_noFF_24V.json`. Bốn họ, bản không FF: PI, HAC-Δu (`HACpurePI4H`),
  FC-Δu (`FuzzypurePI4H`), HAC-u cơ bản (`HACpure`). Tham số đóng băng trong
  `sim/results/pure_pi4h_fc/tuned_params.json`; sha256 của plan, file tham số và ELF ghi trong
  `session.json` (`provenance`).
- Firmware 0.2.7 (0.2.6 cộng sửa lỗi đọc lệnh `CTRL` có id hai chữ số và 9 tham số; đã kiểm tra
  trên board: tham số đọc lại bằng `?` khớp ≤ 1e-6).
- Nguồn bàn cố định 24 V, phòng điều hòa 26 °C, **không có quạt** nên không có nhiễu gió: chỉ tiêu
  chống nhiễu không đo được ở E3a. `BOOST 0`, mọi bộ khởi động từ u = 0, SP 40 °C, 900 s mỗi lần
  (như kịch bản cold_start_25 mô phỏng).
- 5 khối, thứ tự 4 cấu hình xáo trong mỗi khối (seed 20261023).
- Tiền điều kiện: tham chiếu nền là trung bình IMU và MCU khi cả hai phẳng (|độ dốc| ≤ 0,05 K/phút)
  trong 600 s, sấy và quạt tắt. Trước mỗi lần chạy: IMU ≤ nền + 0,3 K, trung bình MCU 60 s ≤ nền +
  0,3 K, rồi IMU phẳng 120 s trong ±0,3 K quanh nền (tối đa 3600 s mỗi bước). Kết quả từng lần ghi
  ở `precondition_met` trong `meta.json`.

## Chỉ tiêu

Tính bằng `bench/analyze_runs.py` trên số đo lượng tử của board (nhiệt độ thật không quan sát được).

Chính (2):
1. RMS sai số đo được trong 300 s cuối (600–900 s), `ss_rms_K`.
2. Độ hoạt động lệnh A_u (tổng biến thiên u mỗi phút) cùng cửa sổ, `u_tv_per_min`.

Phụ: thời gian sẵn sàng calib (10 lần đọc liên tiếp trong ±0,5 K và lệch nhau ≤ 0,125 K),
thời gian xác lập ±0,5 K, vọt lố đo được, sai số trung bình 300 s cuối, tỷ lệ số đo khác 40,000,
năng lượng sấy (R = 47,1 Ω đo bằng đồng hồ; điện áp là số board đọc, chưa hiệu chuẩn độc lập).

## So sánh

- Họ so sánh: HAC-Δu là tham chiếu; ba hiệu PI − HAC-Δu, FC-Δu − HAC-Δu, HAC-u − HAC-Δu.
- Ghép cặp theo khối (cùng chỉ số lặp r): hiệu trong khối, trung bình và khoảng tin cậy 95 % theo
  phân phối t (bậc tự do = số cặp − 1), kèm từng hiệu riêng (`analyze_runs.py --paired HACpurePI4H`).
- Không dùng p-value làm kết luận chính và không hiệu chỉnh so sánh bội; với 5 khối, kết luận dựa
  trên độ lớn hiệu và khoảng tin cậy. Báo cáo bảng từng lần chạy.
- Mỗi lần chạy là một mẫu; các dòng telemetry không phải mẫu lặp.

## Loại trừ

- Chỉ loại lần chạy có lỗi thiết bị (`fault …`), mất liên lạc (board tự về IDLE) hoặc log hỏng
  (khoảng trống `t_ms` trong `C.csv` > 2 s). Báo cáo số lần và lý do; không chạy bù thay thế âm thầm.
- Giữ mọi ngoại lai nhiệt hợp lệ. Lần chạy có `precondition_met = false` vẫn giữ trong phân tích
  chính; thêm một phân tích độ nhạy bỏ các lần đó.

## Thời gian tính trên MCU (DWT)

- Lấy từ trường `cycles` của dòng `C` trong chính các lần chạy E3a: DWT->CYCCNT quanh một lần
  `ctrl_update()` (gồm ước lượng tốc độ đổi nhiệt bên trong; không gồm ánh xạ u sang PWM
  `apply_heater()`), STM32H723 ở 192 MHz.
- Gọi từ vòng lặp chính, ngắt **bật** (SysTick, USART1): giá trị lớn nhất có thể gồm thời gian ngắt.
- Build `-O2`, `-mfpu=fpv5-d16 -mfloat-abi=hard`, I-cache bật, D-cache tắt. Hàm liên thuộc và bảng
  ngữ nghĩa tính trước một lần trong `ctrl_configure()`, không tính vào thời gian cập nhật.
- Báo cáo trung vị, lớn nhất và số mẫu cho từng họ, gộp mọi lần chạy hợp lệ.

## Thay đổi sau khi viết

- 28/10/2026, 12:16–12:20 (UTC+7): người dùng yêu cầu nạp firmware thí nghiệm và tiếp tục
  E3a rồi E1, xác nhận phòng 26 °C, nguồn bàn 24 V, không quạt. Firmware ban đầu trên board
  không khớp ELF của thí nghiệm; chưa gửi lệnh RAM khi phát hiện sai khác. Sau khi được phép
  nạp lại, OpenOCD program/verify/reset thành công; ELF có SHA-256
  `c0946fa1031d15efc89279cf9e4199420872e9bbf50b4bc9490e48f5a235f520`, khớp phiên E3a cũ.
  Smoke không sấy (`data/stlink_20261028_121657`) xác nhận telemetry mới, nguồn khoảng
  24,07 V, không lỗi, kết thúc IDLE/PWM 0. Không sửa firmware, plan hoặc tham số đóng băng.
  Điều phối tại `data/campaign_20261028_121753/state.json`: chờ nền nghỉ 1200 s với cả IMU/MCU
  có |độ dốc| ≤ 0,01 K/phút, tối đa 3 h; chỉ sau khi bước nghỉ kết thúc sạch mới resume
  E3a từ index 18 (lượt bị ngắt hạn giờ, lưu attempt mới) rồi index 19. Sau E3a đủ lượt hợp lệ
  và xác nhận tắt sấy mới chuyển E1. Giới hạn vận hành của chuỗi mới là 00:19:47 ngày 29/10
  (UTC+7), không dùng lại hạn giờ 24/10. Chưa xem các chỉ tiêu nhiệt E3a.
  Kiểm tra hoàn tất trong `bench/day_run.py` xét timestamp C trước khi đếm: attempt
  `13_HACpurePI4H_r3_a2` có gap 2,6 s bị loại theo quy tắc đã khóa, giữ nguyên dữ liệu và
  metadata; attempt `13_HACpurePI4H_r3` có gap đạt ngưỡng vẫn được giữ. Cơ chế này chỉ dùng
  để quyết định chuyển bài thử, không tự cập nhật bảng/hình/bài báo.

- 23/10, 14:32: mất SWD giữa lần `01_PI_r0` (OpenOCD: `jtag status contains invalid mode value -
  communication failure`, không tự nối lại), board tự về IDLE sau 5 s, script dừng vì telemetry
  đứng. Lần này bị loại vì lỗi liên lạc, thư mục giữ nguyên. Từ đây transport tự khởi động lại
  OpenOCD sau 3 lần đọc lỗi liên tiếp, `run_plan.py` ghi lần hỏng rồi chạy tiếp. Phiên được chạy
  tiếp (`--resume`, cùng seed và thứ tự) từ lần thứ 2, có lấy lại mốc nghỉ
  (`resume_<thời_điểm>.json`); PI khối 0 chạy lại thành `01_PI_r0_a2`. Không đổi chỉ tiêu hay
  cách so sánh. Lúc đó chưa xem số đo nhiệt nào ngoài kiểm tra log của lần 1.
- 23/10, 17:14: ST-Link biến mất khỏi USB (Windows: Present = False) khi board đang nguội trước
  lần thứ 5 (`HACpure` khối 1). OpenOCD khởi động lại không mở được adapter (`open failed`); lần 5
  và 6 bị ghi `host error` ngay trong bước nguội, chưa tạo thư mục chạy, rồi script dừng theo quy
  tắc hai lần liền. Khối 0 đủ 4/4 lần hợp lệ. Chạy tiếp bằng `--resume … --start 4` (docs/11).
- 23/10, khoảng 17:14–21:00: người dùng chủ động ngắt điện board và ST-Link (xác nhận lúc 21:30),
  không phải lỗi phần cứng; ST-Link rớt khỏi USB lúc 17:14 là cùng sự kiện. `resume_*.json` của lần
  chạy tiếp ghi lý do "power outage": đó là mô tả sai, đúng là ngắt điện có chủ ý. PC không khởi
  động lại. Firmware trên flash vẫn là 0.2.7. Chạy tiếp lúc 21:14 bằng `--resume … --start 4`, lấy lại
  mốc nghỉ từ board vừa cấp điện lại (cửa sổ phẳng 600 s cho cả IMU và MCU). Không đổi chỉ tiêu
  hay cách so sánh; chưa xem số đo nhiệt nào.
- 23/10, 22:51: mốc nghỉ lấy lúc 21:14 (IMU 32,885 °C, MCU 34,35 °C) chỉ 16 phút sau khi board có
  điện lại, khi board còn ấm dần. Sau lần 5 (`04_HACpure_r1`, hợp lệ), board nghỉ 1 h vẫn ở IMU
  34,75 °C, MCU 35,67 °C (sấy tắt), bước nguội trước lần 6 hết giờ (`! cooldown timeout`). Dừng
  phiên khi lần 6 chưa bắt đầu, chạy tiếp `--start 5` với mốc nghỉ mới. Mốc nghỉ sau khi cấp điện
  lại cần board đã có điện lâu hơn hằng số thời gian chậm của nó (cỡ 10 phút trở lên); cửa sổ phẳng
  600 s không đủ để phát hiện trôi chậm này. Không đổi chỉ tiêu hay cách so sánh.
- 23/10, khoảng 22:55: điều hòa được bật lại (phòng đã ấm lên trong lúc ngắt điện). Dừng lần lấy mốc
  nghỉ đang chạy, vì ngưỡng 0,05 K/phút trong 600 s để lọt trôi chậm của phòng đang nguội. Trước khi
  chạy tiếp, `bench/wait_rest.py` giữ board nghỉ tới khi IMU và MCU cùng trôi ≤ 0,01 K/phút trong
  1200 s (log `data/rest_before_E3a_resume_*.csv`), rồi `--resume … --start 5` lấy mốc mới như cũ.
  Không đổi file plan, chỉ tiêu hay cách so sánh.

- 24/10, 00:50: kiểm tra tiếp nhận: `run_plan.py` PID 13584 và OpenOCD PID 15584 vẫn chạy;
  7/20 vị trí có `status = ok`, lần 8 đang chờ nguội, chưa tạo thư mục đo. Script qua đêm đang
  chạy có sẵn E3c rồi E1, nên không mở phiên SWD thứ hai và không chạy resume trùng. SHA-256
  của plan, tham số và ELF hiện có khớp `session.json`. Chưa xem chỉ tiêu nhiệt E3a.
- 24/10, 00:50: chuẩn bị hậu xử lý tự động bằng `paper/generated/complete_e3a.py`: chỉ đợi tiến
  trình E3a kết thúc và đủ đúng một lần `ok` cho mỗi họ trong cả 5 khối rồi mới gọi lệnh refresh.
  Bổ sung chốt kiểm tra metadata **trước khi tính chỉ tiêu** vào `refresh_e3a.py`; kiểm tra đủ
  khối phân biệt, không chỉ đếm số lần. Hình chỉ lấy đúng các lần qua tiêu chí loại trừ đã khóa
  (bản cũ của plot chỉ xét `status`, chưa xét khoảng trống C > 2 s). Xuất thêm cờ tiền điều kiện,
  hiệu từng khối và phân tích độ nhạy bỏ `precondition_met = false` như đã định ở trên. Tiến trình
  hậu xử lý không truy cập phần cứng; E3c/E1 do script qua đêm hiện có quản lý. Chưa thay bảng
  hay ô TBD trong bản thảo khi chưa đủ khối. Không đổi chỉ tiêu, ngưỡng loại hay cách so sánh;
  không sửa plan, tham số hoặc firmware. Kiểm tra công cụ bằng metadata/dữ liệu giả riêng,
  không dùng số đo nhiệt E3a để thử.
- 24/10, 00:55: tiến trình hậu xử lý PID 26768 đang đợi PID 13584; trạng thái ở
  `data/e3a_postprocess/state.json`, log ở `observer_console.log`. Bảy kiểm tra tự động đã qua;
  thử toàn bộ refresh → tích hợp → LaTeX trên **dữ liệu giả** tại
  `data/e3a_postprocess_smoke/20261024_005357/` đã build và kiểm tra trang bảng/hình, không có
  lỗi tham chiếu hoặc tràn khung trong log. Bảng ghép cặp trong bài trình bày hai chỉ tiêu chính
  để đọc được ở khổ trang; các hiệu phụ và từng hiệu trong khối vẫn có đủ ở báo cáo. Thêm chốt
  đọc **chỉ timestamp C** để kiểm tra ngưỡng 2 s trước khi tính bất kỳ chỉ tiêu nhiệt nào. Bản
  thảo thật vẫn giữ các ô TBD cho đến khi E3a hoàn tất; kết quả giả không được chép vào bài thật.
- 24/10, kiểm tra lúc 05:07: E3a vẫn chạy (Python PID 13584, OpenOCD PID 15584), 9/20 vị trí
  có trạng thái `ok`; lần 10 (`HACpure` khối 2) đang chờ nguội và đã báo `! cooldown timeout`.
  Hai lần mới hoàn tất `07_FuzzypurePI4H_r1` và `08_FuzzypurePI4H_r2` đều có
  `precondition_met = false`: log lần 8 báo `cooldown: not stable after 3600 s, continuing`,
  lần 9 báo cả `cooldown timeout` và không ổn định sau 3600 s. Thời gian host gồm chờ nguội
  và đo lần lượt 5001 s và 8166 s. Đây là lỗi đạt tiền điều kiện, chưa xác định nguyên nhân;
  không suy ra điều hòa hay nguồn đã thay đổi. Theo kế hoạch đã khóa, giữ các lần này trong
  phân tích chính nếu không có lỗi thiết bị/log, đồng thời phân tích độ nhạy bỏ chúng. Không
  tự chạy bù, đổi mốc, sửa plan hay ngắt phiên đang chạy. Log hiện ghi không có firmware TX
  drops hoặc link restart; khoảng poll lớn nhất 1,38 s không thay thế kiểm tra khoảng trống C.
  E3c/E1 chưa bắt đầu; hậu xử lý PID 26768 vẫn đợi. Chưa xem chỉ tiêu nhiệt E3a.
- 24/10, kiểm tra lúc 06:50: đã có 10/20 vị trí `ok`, đang chờ nguội trước lần 11
  (`HACpurePI4H` khối 2). Lần 10 (`09_HACpure_r2`) hoàn tất lúc 06:20:09 với
  `precondition_met = false`, sau `cooldown timeout` và `cooldown: not stable after 3600 s,
  continuing`; tổng thời gian host gồm chờ và đo 8165 s. Như vậy các lần 8, 9, 10 đều không
  đạt tiền điều kiện; giữ nguyên quy tắc phân tích chính và độ nhạy đã khóa, không chạy bù
  hay đổi mốc. Python, OpenOCD và hậu xử lý vẫn hoạt động; chưa có firmware TX drops hoặc
  link restart theo console, khoảng poll lớn nhất 1,45 s. Chưa kiểm tra khoảng trống C hoặc
  xem chỉ tiêu nhiệt; chưa đủ 5 khối. E3c/E1 và cập nhật kết quả thật vào bản thảo vẫn chờ E3a.
- 24/10, 06:53: người dùng cho biết đã đổi địa điểm đặt thí nghiệm và nghi đây là nguyên nhân
  nền thay đổi. Chưa có thời điểm chuyển hoặc xác nhận nhiệt độ/gió ở chỗ mới; đã hỏi bổ sung
  để đối chiếu với từng lần đo. Việc chuyển địa điểm là thông tin do người dùng cung cấp;
  quan hệ nhân quả với các lần 8–10 không đạt tiền điều kiện chưa được xác nhận. Khi kiểm tra,
  lần 11 vẫn ở giai đoạn chờ nguội, chưa có thư mục đo. Chưa đổi mốc tham chiếu, không sửa
  plan và chưa xem chỉ tiêu nhiệt; giữ nguyên dữ liệu và quy tắc phân tích đã khóa.
