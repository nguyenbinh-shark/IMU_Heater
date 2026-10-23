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
