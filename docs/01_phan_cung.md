# 1. Phần cứng và đấu nối

## Board và chân sử dụng

Board DM-MC02 (STM32H723VGT6). Firmware thí nghiệm chỉ dùng các chân sau:

| Chức năng | Chân | Ngoại vi | Ghi chú |
|---|---|---|---|
| Máy sấy IMU | PB1 | TIM3_CH4, PWM 800 Hz | MOSFET Q9, dãy điện trở lấy nguồn từ VCC_IN |
| Quạt làm mát / tạo gió | PA2 | TIM2_CH3, PWM 25 kHz | Hàng `TIM2_CH3` trên header servo (có sẵn 5V và GND) |
| Đo áp VCC_IN | PC4 | ADC1_INP4 | Phân áp 1:11 |
| Nhiệt độ MCU | — | ADC3, cảm biến nội | Chỉ dùng làm đại diện nhiệt độ board, chưa hiệu chuẩn |
| BMI088 | PB13, PC1, PC2_C; CS PC0, PC3_C | SPI2 | Gyro ±250 °/s, 1 kHz; nhiệt độ 0.125 K, cập nhật 1.28 s |
| Link với PC | PA9 (TX), PA10 (RX) | USART1, 460800 baud | Đầu GH 3 chân `USART1` (T R G) |
| Nguồn motor XT30 OUT1/OUT2 | PC14, PC13 | GPIO | **Luôn TẮT** trong firmware này |
| 5V ra ngoài | PC15 | GPIO | Bật, để cấp nguồn cho quạt |

**Đảo IMU**: BMI088 và dãy điện trở sấy nằm trên một đảo PCB 5 × 7 mm, dày 2 mm, cắt rời
khỏi board ở 3 cạnh, chỉ nối qua một cầu rộng 3 mm để đi dây. Dãy sấy theo sơ đồ là R77–R84,
R88, R89, mỗi con 470 Ω/0402/1 %, song song, nên R = 47 Ω (0,61 W ở mức chặn 5 %, 24 V). Đường cắt vừa cách nhiệt (đảo nhỏ
nên sấy nhanh) vừa chặn ứng suất cơ từ board sang IMU. Trong mô hình 3 nút của `sim/plant.py`,
đảo là nút h, vỏ BMI088 là nút i, phần còn lại của board là nút b, và cầu nối là R_hb.

Firmware này **thay thế firmware robot**. Thí nghiệm xong phải nạp lại firmware robot.
Trong thời gian chạy firmware thí nghiệm, motor không có điện vì PC13/PC14 luôn ở mức thấp.

## Nguồn cấp

- Dùng **nguồn bàn có chỉnh áp**, nối vào cổng Amass/XT30 VCC_IN. Không dùng pin cho E1–E4:
  áp pin trôi trong lúc chạy, nên các lần lặp không còn cùng điều kiện.
- Đặt giới hạn dòng khoảng 1 A.
- E3b chạy ở 21 V để giả lập pin gần cạn. Các thí nghiệm còn lại chạy ở 24 V.

## Adapter USB-UART

Dùng adapter mức logic **3.3 V** (CP2102, CH340, FT232…).

```
Adapter            Board, đầu GH "USART1"
  RX  <----------- T  (PA9)
  TX  -----------> R  (PA10)
  GND ------------ G
  (không nối VCC của adapter)
```

## Quạt

Quạt 5 V nhỏ (30–40 mm, ≤ 200 mA). Chân MCU không kéo trực tiếp được quạt, phải qua MOSFET:

```
 Header servo, hàng TIM2_CH3:   S (PA2)    5V      GND
                                 |          |        |
                               100 Ω        |        |
                                 |          +--------|-----+------+
                                 +-- G      |        |     |      |
                                 |  AO3400  |      quạt +  |    diode 1N5819
                              100 kΩ   D ---+---- quạt −   |  (cathode về 5V)
                                 |     S                   |
                                GND ---+-------------------+
```

- MOSFET N kênh mức logic, ví dụ AO3400 hoặc IRLML6344.
- 100 Ω nối tiếp vào gate; 100 kΩ từ gate xuống GND để quạt tắt khi MCU reset.
- Diode chống ngược mắc song song với quạt.
- **Cố định quạt** ở một vị trí đánh dấu được, cách đảo IMU khoảng 10 cm, thổi thẳng vào
  đảo. Quạt vừa dùng để làm nguội giữa các lần chạy, vừa tạo nhiễu gió có thể lặp lại
  (kịch bản E2, E3). Dịch chuyển quạt giữa chừng sẽ làm dữ liệu không còn so sánh được.

## Đo trước khi chạy

1. **Điện trở sấy R_heater** (bắt buộc cho `identify.py`): tắt nguồn, đo hai đầu một điện
   trở sấy bất kỳ trên đảo IMU. Vì cả dãy mắc song song, số đo là điện trở tương đương của
   cả dãy. Theo sơ đồ phải ra khoảng 47 Ω; ra khoảng 52 Ω nghĩa là có một con bị hở. Kiểm tra chéo trong E0: ΔI nguồn ≈ duty·V/R.
2. **Hệ số VCAL**: trong E0, so số đo VCC_IN của board (cột `vbat` trong `G.csv`) với đồng hồ
   vạn năng. VCAL = V_đồng_hồ / V_board. Truyền vào các lần chạy sau bằng `--vcal`.
3. **Nhiệt kế phòng**: đặt cạnh board, ngoài luồng gió quạt. Nhập số đo khi `run_plan.py` hỏi.

## An toàn có sẵn trong firmware

| Cơ chế | Ngưỡng | Hành động |
|---|---|---|
| Quá nhiệt | IMU ≥ 60 °C | Tắt sấy, bật quạt 100 %, khóa lỗi (`E,OVERTEMP`). Mở khóa bằng `CLR` khi < 50 °C |
| Quá nhiệt MCU, dự phòng (từ 0.2.0) | Cảm biến nội MCU ≥ 75 °C trong 3 lần đọc liên tiếp (300 ms) | Tắt sấy, bật quạt 100 %, khóa lỗi (`E,MCU_OVERTEMP`). `CLR` cần IMU < 50 °C và MCU < 65 °C. MCU xa điện trở sấy (+1 K khi IMU +8 K ngày 22/10), nên đây chỉ bắt trường hợp cả board nóng, không thay ngắt 60 °C |
| Nhiệt độ đứng (từ 0.2.0) | Sấy ≥ 50 % công suất trần liên tục 30 s mà thanh ghi nhiệt BMI088 không đổi lần nào | Tắt sấy, khóa lỗi (`E,STALE_TEMP`) tới khi reset. Bảo vệ khi thanh ghi bị treo nhưng SPI vẫn trả lời: khi đó ngắt 60 °C cũng không hoạt động. Chạy hở vòng ≥ 2,5 % lâu tới xác lập có thể ngắt nhầm nếu số đo đứng yên 30 s |
| Mất liên lạc PC | 5 s không có lệnh nào | Về IDLE, tắt sấy (`E,LINK_TIMEOUT`). `run_plan.py` gửi `HB` mỗi 1 s |
| Giới hạn duty | 5 % ở 24 V (theo code hãng), giữ cố định công suất khi áp thấp hơn, trần cứng 7 % | Áp dụng ở mọi chế độ |
| IMU không phản hồi | Sai chip ID lúc khởi động | Khóa sấy tới khi reset |
| Treo firmware | IWDG ~1 s | Reset MCU, chân sấy về mức thấp |
| Lỗi phần cứng CPU (HardFault, NMI từ 0.2.0, …) | Ngay lập tức | Kéo chân sấy PB1 xuống thấp, chờ IWDG reset |

**Lưu ý khi debug:** IWDG bị đóng băng khi debugger dừng CPU, còn TIM3 vẫn xuất PWM. Đặt
breakpoint lúc đang sấy thì heater giữ nguyên duty cho tới khi chạy tiếp. Chỉ dừng CPU khi
ở IDLE.

## Build và nạp firmware

```bash
# WSL (Ubuntu) có arm-none-eabi-gcc và make
cd /mnt/p/Prj_STM32/IMU_Heater/firmware
make -j8          # -> build/imu_heater_rig.hex / .bin / .elf
```

Nạp `build/imu_heater_rig.hex` bằng DAPLink (công cụ `tools/dap_flasher.pyw` hoặc
`tools/flash_dap.sh` trong repo robot), ST-Link, hoặc STM32CubeProgrammer.
Kiểm tra sau khi nạp: mở cổng COM ở 460800 baud, phải thấy dòng `G,...` 50 lần/s; gửi
`PING` thì nhận `I,PONG`.
