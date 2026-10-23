# 2. Giao thức UART

USART1, 460800 baud, 8N1. Dạng văn bản ASCII, mỗi dòng kết thúc bằng `\n`. Mọi trường là
số nguyên đã nhân hệ số, để firmware không phải in số thực.

## Lệnh từ PC

| Lệnh | Ý nghĩa | Phản hồi |
|---|---|---|
| `HB` | Heartbeat. Mọi lệnh đều làm mới bộ đếm mất liên lạc | không |
| `PING` | Kiểm tra link | `I,PONG` |
| `?` | Trạng thái | `S,...` |
| `MODE IDLE\|OPEN\|EXT\|CTRL` | Chế độ: tắt / duty cố định / u từ PC / bộ điều khiển trên MCU | `I,OK,MODE,<m>` |
| `DUTY <f>` | Duty cho chế độ OPEN (0.03 = 3 %), bị chặn theo giới hạn công suất | `I,OK,DUTY` |
| `U <u>` | u ∈ [0, 1] cho chế độ EXT, gửi sau mỗi dòng `C` | không (để giảm tải) |
| `CTRL <id> [p0 … p8]` | Chọn bộ điều khiển: 0 Vendor, 1 PI, 2 Fuzzy, 3 HAC, 4 Fuzzy thuần, 5 HAC thuần (từ 0.2.2), 6 Fuzzy thuần gia số, 7 HAC thuần gia số (từ 0.2.3), 8 và 9: như 6 và 7 nhưng 15 nhãn (từ 0.2.4), 10 HAC-Δu bốn gia tử, 11 FC-Δu cùng 11 nhãn (9 tham số). Id hai chữ số và đủ 9 tham số chỉ đọc đúng từ **0.2.7**: bản trước đọc `CTRL 10` thành PI và cắt dòng lệnh sau 8 từ. Tham số giống file tham số của plan (`tuned_file`) | `I,OK,CTRL,<id>` |
| `FF 0\|1` | Bù áp pin | `I,OK,FF,<v>` |
| `SP <°C>` | Điểm đặt, 20–55 °C | `I,OK,SP,<v>` |
| `FAN <f>` | Quạt 0–1 | `I,OK,FAN,<v>` |
| `RST` | Xóa trạng thái bộ điều khiển (u = 0, tích phân = 0), hủy khởi động nhanh đang chạy | `I,OK,RST` |
| `BOOST <K> <τ> <margin> <settle>` | Bật khởi động nhanh cho `MODE CTRL` (từ 0.2.0). `K`: mức tăng xác lập ở u = 1 (K), `τ` (s), `margin` (K, 0–2), `settle` (s, 0–30). `BOOST 0` tắt | `I,OK,BOOST,<K>` |
| `CLR` | Mở khóa lỗi quá nhiệt / SPI / MCU_OVERTEMP khi IMU < 50 °C và MCU < 65 °C. Không mở được IMU và STALE_TEMP (cần reset) | `I,OK,CLR` |
| `VCAL <k>` | Hệ số hiệu chỉnh VCC_IN, 0.8–1.2 | `I,OK,VCAL,<k>` |

Lệnh sai hoặc bị từ chối: `I,ERR,<lệnh>,<lý do>`.

Tham số bộ điều khiển:
- PI: `[log10 Kp, log10 Ti]`
- Fuzzy: `[log10 Ke, log10 Kd, log10 Ku, γ_in, γ_out, θ_in, θ_out]`
- HAC: `[log10 Ke, log10 Kd, log10 Ku, α_in, α_out, θ_in, θ_out]`
- Fuzzy và HAC nhận cả dạng 5 tham số cũ (θ_in = θ_out = 0,5, đối xứng). θ bất đối xứng có từ
  firmware 0.2.1.
- Fuzzy thuần: `[θ_e, γ_e, θ_d, γ_d, θ_u, γ_u]`; HAC thuần: `[θ_e, α_e, θ_d, α_d, θ_u, α_u]`.
  Dạng vị trí, không có hệ số khuếch đại: e ∈ [−15, 15] K và de/dt ∈ [−3, 3] K/s đổi tuyến tính
  sang [0, 1], đầu ra trên [0, 1] chính là u. Không có tích phân. Từ firmware 0.2.2.
- Fuzzy thuần gia số: `[γ_e, γ_d, γ_u]`; HAC thuần gia số: `[α_e, α_d, α_u]`. u += Δu, miền
  cố định e ∈ [−5, 15] K, de/dt ∈ [−3, 1] K/s, Δu ∈ [−1, 1] mỗi lần cập nhật; θ suy từ miền
  (0,25; 0,75; 0,5) để sai số 0 nằm đúng nhãn W. Từ firmware 0.2.3. Bản 15 nhãn (CTRL 8, 9, từ
  0.2.4) cùng tham số: HAC thêm một tầng gia tử (VVc, LVc, VLc, LLc), FC 15 hàm liên thuộc.
- HAC-Δu bốn gia tử (CTRL 10) và FC-Δu (CTRL 11): `[a, ρ_n, ρ_p]` lần lượt cho e, de/dt và Δu
  (9 tham số), cùng miền với bản thuần gia số. 11 nhãn mỗi biến (gia tử L, P | M, V, một tầng); FC
  dùng đúng 11 tâm nhãn đó, chỉ khác cách suy luận (min/max/trọng tâm so với nội suy trên mặt
  ngữ nghĩa). Đây là hai họ chính của bài, cùng PI và HAC thuần (CTRL 5).

### Khởi động nhanh (`BOOST`)

Khi đã bật, mỗi lần vào `MODE CTRL` firmware lấy số đo nhiệt mới nhất y0 làm nền và chạy
theo mô hình bậc nhất (`firmware/App/boost.c`):

1. **Toàn công suất** (u = 1) trong `−τ·ln(1 − (SP − margin − y0)/K)` giây, tối đa 10 s, hẹn
   giờ theo tick 1 ms của MCU.
2. **Giữ** u_hold = (SP − y0)/K trong `settle` giây, không phản hồi, chờ cảm biến trễ báo kịp.
3. **Giao cho bộ điều khiển** đã chọn bằng `CTRL`, nạp sẵn u_hold (PI: tích phân = u_hold).

Nếu y0 ≥ SP − margin thì bỏ qua bước 1–2, vào thẳng bước 3. Đổi `SP` giữa chừng không tính
lại; `RST`, `CTRL`, `MODE` khác hoặc lỗi đều hủy. Trong bước 1–2, dòng `C` báo u đang áp.

Từ 0.2.1, bước 1–2 luôn bù áp nguồn như `FF 1` (duty nhân (24/V)²), kể cả khi bộ điều khiển chạy
`FF 0`: thời gian toàn công suất tính theo công suất ở 24 V, nên pin đầy 25,2 V mà không bù thì
công suất dư 10 % và mô phỏng vọt khoảng 2 K. Bước 3 vẫn theo `FF` đã đặt.

Giá trị theo lần đo 22/10 (`data/stlink_20261022_115648/first_order_fit.json`), ở 24 V với
`FF 0`: `K` = 9,05 K/% × 5 % ≈ 45,27, `τ` ≈ 14,95 s. Ví dụ:

```
FF 0
SP 40
CTRL 1 -2 1.30103        # PI giữ nhiệt: Kp 0.01 /K, Ti 20 s
BOOST 45.27 14.95 0.3 5
MODE CTRL
```

Mô hình chỉ có một hằng số thời gian, không có trễ bậc cao. Lần đo 22/10 vọt khoảng +0,4 K so
với đích khi boost đúng giờ, nên `margin` mặc định 0,3 K. Cần chỉnh lại trên board.

## Dòng từ board

### `G`: telemetry 50 Hz

`G,t_ms,gx,gy,gz,n,traw,vbat_mV,mcu_mC,duty_cnt,fan_pm,mode,faults`

| Trường | Đơn vị |
|---|---|
| `t_ms` | ms từ lúc khởi động (thời gian thiết bị) |
| `gx gy gz` | trung bình gyro trong 20 ms, đơn vị 1e-4 °/s |
| `n` | số mẫu gyro trong cửa sổ (≈ 20) |
| `traw` | thanh ghi nhiệt BMI088; °C = traw·0.125 + 23 |
| `vbat_mV` | VCC_IN đã nhân VCAL |
| `mcu_mC` | nhiệt độ MCU, m°C |
| `duty_cnt` | compare hiện tại trên 10000 |
| `fan_pm` | quạt, phần nghìn |
| `mode` | 0 IDLE, 1 OPEN, 2 EXT, 3 CTRL |
| `faults` | bit: 1 IMU, 2 OVERTEMP, 4 SPI, 8 STALE_TEMP, 16 MCU_OVERTEMP |

### `C`: mỗi lần cảm biến nhiệt cập nhật (~1.28 s)

`C,t_ms,seq,traw,trig,mode,ctrl,ff,sp_mK,u_ppm,duty_cnt,vbat_mV,cycles`

- `trig = 0`: phát hiện giá trị thanh ghi đổi. `trig = 1`: giá trị không đổi một chu kỳ, coi
  như đã cập nhật (BMI088 không có cờ báo nhiệt mới, firmware đọc mỗi 20 ms).
- `u_ppm`: u × 1e6 (u của PC ở chế độ EXT).
- `cycles`: số chu kỳ CPU (DWT, 192 MHz) của lần cập nhật bộ điều khiển gần nhất. Đây là
  số liệu thời gian tính đưa vào bài.

Ở chế độ CTRL, bộ điều khiển chạy ngay trước khi gửi dòng `C`. Riêng Vendor chạy mỗi 1 ms
giống code hãng. Ở chế độ EXT, PC trả `U` sau mỗi dòng `C`.

### Các dòng khác

- `I,BOOT,<version>,<acc_id>,<gyro_id>,<imu_err>`: lúc khởi động (accel 30 = 0x1E, gyro 15 = 0x0F).
- `E,<OVERTEMP|SPI|IMU|STALE_TEMP|MCU_OVERTEMP|LINK_TIMEOUT>`: sự kiện lỗi.
- `S,mode,ctrl,ff,sp_mK,fan_pm,faults,tx_dropped,vcal_ppm,n,p0_ppm,…`: trả lời `?`.

## Ánh xạ u sang duty

Giống hệt `sim/plant.py` và `firmware/App/heater_map.h`:

```
scale = (24 / V)²
cap   = min(5 % · max(scale, 1), 7 %)
duty  = clamp(u · 5 % · (FF ? scale : 1), 0, cap)
```
