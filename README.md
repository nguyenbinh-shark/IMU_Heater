# IMU Heater: điều khiển nhiệt độ IMU trên DM-MC02

Thiết kế, mô phỏng và thí nghiệm hệ sấy giữ nhiệt BMI088 trên board DM-MC02 (STM32H723).
Có 4 bộ điều khiển: Vendor (code hãng), PI, Fuzzy (Mamdani), HAC (đại số gia tử); mỗi bộ có
và không có bù áp pin (FF).

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `firmware/` | Firmware thí nghiệm cho STM32H723: sấy, quạt, đo VCC_IN, BMI088, link USART1, 4 bộ điều khiển bằng C. Makefile, không dùng RTOS |
| `bench/` | Phía PC: link UART (`rig.py`), chạy kế hoạch thí nghiệm (`run_plan.py`), rig giả để chạy thử (`fake_rig.py`), phân tích (`identify.py`, `analyze_runs.py`, `replay.py`, `analyze_gyro.py`) |
| `bench/plans/` | Kế hoạch E0–E4 dạng JSON |
| `sim/` | Mô hình nhiệt, bộ điều khiển Python (bản tham chiếu), tối ưu tham số, Monte Carlo |
| `tests/` | Bản C so với Python; chạy toàn bộ script trên rig giả |
| `docs/` | Phần cứng và đấu nối, giao thức UART, quy trình thí nghiệm |
| `data/` | Các lần đo tham chiếu ngày 22/10/2026 được lưu trong repo; lần chạy mới mặc định không đưa vào git |

Đọc theo thứ tự:
1. [docs/01_phan_cung.md](docs/01_phan_cung.md): chân, đấu adapter UART và quạt, đo trước khi chạy, an toàn.
2. [docs/02_giao_thuc_uart.md](docs/02_giao_thuc_uart.md): lệnh và định dạng dữ liệu.
3. [docs/03_quy_trinh_thi_nghiem.md](docs/03_quy_trinh_thi_nghiem.md): E0–E4, phân tích, đối chiếu với đóng góp của bài.
4. [sim/README.md](sim/README.md): mô hình, bộ điều khiển, quy trình so sánh công bằng.

## Bắt đầu nhanh

```bash
pip install -r requirements.txt

# 1. Kiểm tra toàn bộ bằng phần mềm (không cần board)
python tests/test_controllers_c.py      # bản C == bản Python (cần gcc trên PATH)
python tests/test_bench_fake.py         # chạy kế hoạch + phân tích trên rig giả

# 2. Build firmware (WSL)
cd firmware && make -j8                 # build/imu_heater_rig.hex

# 3. Nạp, đấu dây theo docs/01, rồi:
cd bench
python run_plan.py plans/E0_check.json --port COM7
```

## Trạng thái

| Phần | Trạng thái |
|---|---|
| Mô phỏng + tối ưu + Monte Carlo | Chạy được. Tham số nhiệt **giả định**, chờ nhận dạng |
| Bộ điều khiển C | Trùng bản Python, sai lệch ≤ 1.5e-6 (`tests/test_controllers_c.py`) |
| Firmware | Đã nạp, verify và thử trên STM32H723 ngày 22/10/2026. Ở VCC_IN ≈24,06 V, PWM 1% làm BMI088 tăng từ 31,9 lên 39,9 °C trong ≈33 s; tắt sấy thì nguội. Không báo lỗi cảm biến. Chưa kiểm chứng giữ nhiệt vòng kín/E1–E4. Xem [biên bản kiểm tra](docs/04_kiem_tra_board.md) |
| Script thí nghiệm + phân tích | Đã chạy trọn trên rig giả. Trên dữ liệu giả, nhận dạng tìm lại tham số đúng trong ~1–2 % |

Thử nhanh bổ sung trên board thực: từ 33 °C, đạt dải **40 °C ±0,5 °C sau 3,78 s** và ở trong dải đến hết cửa sổ điều khiển 90 s. Thuật toán khởi động nhanh hiện chạy trên PC qua ST-Link, chưa tích hợp vào firmware độc lập. Xem [kết quả và giới hạn phép thử](docs/05_on_dinh_nhanh_40C.md).

Firmware thí nghiệm thay thế firmware robot và luôn tắt nguồn motor (PC13/PC14). Xong thí
nghiệm phải nạp lại firmware robot.
