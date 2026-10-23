# IMU Heater: điều khiển nhiệt độ IMU trên DM-MC02

Thiết kế, mô phỏng và thí nghiệm hệ sấy giữ nhiệt BMI088 trên board DM-MC02 (STM32H723).
Có 4 bộ điều khiển: Vendor (code hãng), PI, Fuzzy (Mamdani), HAC (đại số gia tử); mỗi bộ có
và không có bù áp pin (FF).

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `firmware/` | Firmware thí nghiệm cho STM32H723: sấy, quạt, đo VCC_IN, BMI088, link USART1, 4 bộ điều khiển bằng C. Makefile, không dùng RTOS |
| `bench/` | Phía PC: link UART (`rig.py`), chạy kế hoạch thí nghiệm (`run_plan.py`), rig giả để chạy thử (`fake_rig.py`), phân tích (`identify.py`, `analyze_runs.py`, `replay.py`, `analyze_gyro.py`), xem log realtime (`monitor.py`) |
| `bench/plans/` | Kế hoạch E0–E4 dạng JSON |
| `sim/` | Mô hình nhiệt, bộ điều khiển Python (bản tham chiếu), tối ưu tham số, Monte Carlo |
| `tests/` | Bản C so với Python; chạy toàn bộ script trên rig giả |
| `docs/` | Phần cứng và đấu nối, giao thức UART, quy trình thí nghiệm |
| `data/` | Các lần đo tham chiếu ngày 22/10/2026 được lưu trong repo; lần chạy mới mặc định không đưa vào git |

Đọc theo thứ tự:
1. [docs/01_phan_cung.md](docs/01_phan_cung.md): chân, đấu adapter UART và quạt, đo trước khi chạy, an toàn.
2. [docs/02_giao_thuc_uart.md](docs/02_giao_thuc_uart.md): lệnh và định dạng dữ liệu.
3. [docs/03_quy_trinh_thi_nghiem.md](docs/03_quy_trinh_thi_nghiem.md): E0–E4, phân tích, đối chiếu với đóng góp của bài.
4. [docs/07_mo_hinh_nhiet_de_hieu.md](docs/07_mo_hinh_nhiet_de_hieu.md): mô hình nhiệt giải thích cho người không chuyên, câu hỏi phản biện, đoạn văn mẫu.
5. [docs/08_y_tuong_bai_bao.md](docs/08_y_tuong_bai_bao.md): ý tưởng bài báo (HAC), bằng chứng còn thiếu, đánh giá tầm tạp chí.
6. [docs/09_bao_cao_dem_23_10.md](docs/09_bao_cao_dem_23_10.md): so sánh chỉ bộ điều khiển (không boost), hàm chi phí, Pareto, chạy E3 qua ST-Link.
7. [docs/10_E3a_phan_tich_dinh_truoc.md](docs/10_E3a_phan_tich_dinh_truoc.md): E3a bốn họ, chỉ tiêu và cách so sánh định trước, nhật ký sự cố.
8. [docs/11_ban_giao_23_10.md](docs/11_ban_giao_23_10.md): bàn giao việc dở dang, chép gì sang máy khác, lệnh chạy tiếp.
4. [sim/README.md](sim/README.md): mô hình, bộ điều khiển, quy trình so sánh công bằng.

## Bắt đầu nhanh

```bash
pip install -r requirements.txt

# 1. Kiểm tra toàn bộ bằng phần mềm (không cần board)
python tests/test_controllers_c.py      # bản C == bản Python (cần gcc trên PATH)
python tests/test_boost_c.py            # khởi động nhanh firmware trên mô hình đo được (cần gcc)
python tests/test_bench_fake.py         # chạy kế hoạch + phân tích trên rig giả
python tests/test_heat_cycles.py        # tiêu chí giữ/nguội, ghi JSON
python tests/test_heat_cycles_offline.py  # heat_cycles.py chạy trọn trên board giả (cần gcc)
python tests/test_heat_safety.py        # ngưỡng an toàn và đường tắt sấy
python tests/test_plan_checks.py        # run_plan chặn duty hở vòng quá nóng / tham số tune giả định
python tests/test_monitor.py            # đọc log realtime, chỉ tiêu, cửa sổ monitor
python tests/test_plot_export.py        # xuất đồ thị PNG/PDF/SVG, CSV, dòng lệnh, hộp thoại
python tests/test_identify_logs.py      # nhận dạng tìm lại tham số đã biết trên dữ liệu giả

# 2. Build firmware (WSL)
cd firmware && make -j8                 # build/imu_heater_rig.hex

# 3. Nạp, đấu dây theo docs/01, rồi:
cd bench
python run_plan.py plans/E0_check.json --port COM7
```

## Xem log realtime và đánh giá bộ điều khiển

```bash
python bench/monitor.py                              # phiên mới nhất trong data/, tự chuyển khi có phiên mới
python bench/monitor.py data/heat/20261022_145715    # mở một phiên cụ thể
```

Trên Windows có thể mở [run_monitor.cmd](run_monitor.cmd). App chỉ đọc file CSV/JSON mà các script ghi, không kết nối board, nên để mở trong lúc đang đo cũng được. Đọc được mọi loại log: phiên `data/heat/*` (`heat_cycles.py`), các phiên ST-Link (`stlink_*`, `fast_settle_*`, `cooldown_*`) và các lần chạy `run_plan.py` (`G.csv`/`C.csv`).

- **Thẻ trạng thái**: nhiệt IMU, sai số so với điểm đặt, duty, VCC_IN, MCU, chế độ/pha/chu kỳ, lỗi firmware (đã giải mã), và LIVE/đã dừng ghi theo thời điểm file được ghi lần cuối.
- **Đồ thị**: IMU + MCU + điểm đặt ±0,5 °C, duty, VCC_IN. Vùng tô màu là các đoạn đang sấy. Cửa sổ thời gian chọn 1 phút–1 giờ hoặc toàn bộ; dùng toolbar để zoom thì tự cuộn tạm dừng.
- **Chỉ tiêu**: mỗi đoạn sấy (chế độ ≠ IDLE) một dòng: thời điểm vào dải, xác lập, vọt lố, đỉnh, sai số xác lập (TB/RMS), nhiễu max, thời gian trong dải, IAE, duty trung bình, năng lượng (nhập R sấy). Xác lập/vọt lố/nhiễu dùng chung định nghĩa với `analyze_runs.py`.
- **So sánh**: chọn dòng từ các phiên khác nhau, ví dụ PC boost với FW boost, để vẽ chồng tính từ lúc bắt đầu sấy, kèm bảng chỉ tiêu và xuất CSV.
- **Xuất đồ thị…**: hình cho báo cáo/bài báo, gồm phiên đang mở (toàn phiên, khung đang xem, hoặc mỗi đoạn sấy một file với trục thời gian tính từ lúc bật sấy) hoặc bảng so sánh. Xuất PNG/PDF/SVG theo kích thước cm và DPI, nhãn tiếng Việt hoặc tiếng Anh, tùy chọn panel duty/VCC_IN, nhiệt MCU (mặc định tắt vì nhiễu), kèm CSV dữ liệu đúng khoảng đã vẽ. PDF/SVG giữ chữ dạng văn bản. Có nút xem trước; tùy chọn lần trước được nhớ.

Xuất không mở cửa sổ (chạy hàng loạt):

```bash
python bench/monitor.py data/heat/20261022_145715 --export hinh/fw_boost.pdf --range segments --lang en --size 8.5x6 --csv
```

### Bản .exe (không cần Python)

```bat
build_monitor_app.cmd      :: tạo dist\IMU_Heater_Monitor\IMU_Heater_Monitor.exe (~95 MB, cần PyInstaller)
```

Mở `dist\IMU_Heater_Monitor\IMU_Heater_Monitor.exe`. File .exe tự tìm thư mục `data\` bằng cách đi ngược lên từ chỗ nó nằm, nên để `dist\` trong repo. Nếu chép cả thư mục `IMU_Heater_Monitor\` sang máy khác, chọn thư mục log một lần bằng "Mở thư mục…"; app sẽ nhớ thư mục `data\` đó. Các tham số dòng lệnh giống `monitor.py`, kể cả `--export`. `dist\` và `build\` không đưa vào git.

## Nhận dạng mô hình (cho bài báo)

```bash
python bench/identify_logs.py                        # fit phiên 20 chu kỳ, kiểm chứng 5 phiên còn lại
python bench/identify_logs.py --r-heater <Ω đo được> --room <°C phòng>
python bench/identify_logs.py --fit data/<E1>/00_* data/<E1>/01_* data/<E1>/02_* --val data/<E1>/03_*
```

So sánh 3 cấu trúc: FOPDT (M1), 2 nút (M2), 3 nút như `sim/plant.py` (M3). Fit bằng bình phương tối thiểu phi tuyến
trên mô phỏng ZOH chính xác; phiên kiểm chứng chỉ ước lượng lại nhiệt nền. Báo cáo gồm fit %, RMSE, sai số đỉnh, AIC,
khoảng tin cậy 95 % (hiệu chỉnh theo tự tương quan của phần dư) và phân tích khả năng nhận dạng. Xuất ra
`data/identified/<thời_điểm>/`: hình PDF/PNG nhãn tiếng Anh theo cỡ cột Elsevier, `table_params.tex` và `table_models.tex`
(booktabs), CSV, `identified_params.json` (dùng cho `sim/tune.py --plant`), và `report.md` (phương pháp, kết quả, giới
hạn, đoạn văn mẫu tiếng Anh). Đọc được cả log ST-Link và log `run_plan.py` (E1).

Kết quả sơ bộ ([báo cáo](data/identified/20261022_231653/report.md)): M3 có AIC nhỏ nhất, fit 93,6 % trên các phiên
kiểm chứng (RMSE 0,123 K, sai số đỉnh 0,085 K), so với 89,5 % của FOPDT. Hằng số thời gian 0,77 s (lõi IMU), 13,3 s (vùng
sấy) và khoảng 600 s (board, chưa xác định chặt). Đường chậm qua board không nhận dạng riêng từng tham số được vì dữ liệu
chỉ có xung sấy ngắn; cần E1. R sấy lấy theo sơ đồ: 10 × 470 Ω song song = 47 Ω (chưa đo). Với R này nhiệt dung
vùng sấy C_h = 0,14 J/K [0,11; 0,17], khớp ước lượng từ kích thước đảo 5 × 7 × 2 mm (khoảng 0,16 J/K). Phòng 26 °C
(điều hòa) cho board tự tỏa P_self ≈ 0,26 W (nhiệt nền fit 32,9 °C).

## Trạng thái

| Phần | Trạng thái |
|---|---|
| Mô phỏng + tối ưu + Monte Carlo | Chạy được. Tham số mặc định trong `plant.py` là **giả định**, lệch xa board thật (1 % duty: giả định +5,3 K xác lập, đo được ~+11 K với τ ≈ 13 s). Đã có mô hình nhận dạng sơ bộ từ log ngày 22/10 ([báo cáo](data/identified/20261022_231653/report.md)): đường nhanh xác định tốt, đường chậm qua board cần E1. `tuned_params.json` và `sim/results/summary.md` đã tune và đánh giá lại trên mô hình sơ bộ này; tune lại lần cuối sau E1, E2 |
| Bộ điều khiển C | Trùng bản Python, sai lệch ≤ 1.5e-6 (`tests/test_controllers_c.py`) |
| Firmware | Đã nạp, verify và thử trên STM32H723 ngày 22/10/2026. Ở VCC_IN ≈24,06 V, PWM 1% làm BMI088 tăng từ 31,9 lên 39,9 °C trong ≈33 s; tắt sấy thì nguội. Không báo lỗi cảm biến. Chưa kiểm chứng giữ nhiệt vòng kín/E1–E4. Xem [biên bản kiểm tra](docs/04_kiem_tra_board.md). Bản 0.2.0 (khởi động nhanh `BOOST`, ngắt khi nhiệt độ đứng, ngắt dự phòng theo MCU, NMI tắt sấy) đã nạp ngày 22/10 và chạy 23 chu kỳ boost trên firmware ([data/heat](data/heat/README.md): `20261022_145715`, `20261022_195804`) |
| Script thí nghiệm + phân tích | Đã chạy trọn trên rig giả. Trên dữ liệu giả, nhận dạng tìm lại tham số đúng trong ~1–2 % |

Thử nhanh bổ sung trên board thực: từ 33 °C, đạt dải **40 °C ±0,5 °C sau 3,78 s** và ở trong dải đến hết cửa sổ điều khiển 90 s. Thuật toán của lần thử đó chạy trên PC qua ST-Link; bản hẹn giờ trên MCU có trong firmware 0.2.0 nhưng chưa thử trên board. Xem [kết quả, giới hạn và bản firmware](docs/05_on_dinh_nhanh_40C.md).

Thử nguội tự nhiên từ 40 °C: **123 s** để xác nhận dao động ≤0,25 °C trong 60 s; **189 s** để cả cửa sổ ổn định nằm trong ±0,25 °C quanh nền trước sấy (33,79 °C). Board vẫn cấp điện, quạt tắt. Xem [quy trình và dữ liệu](docs/06_thoi_gian_nguoi_tu_40C.md).

Đo lặp 20 chu kỳ **40 ±0,5 °C → giữ đủ 5 s → nguội tự nhiên ổn định 60 s**: xem [data/heat](data/heat/README.md). Mỗi phiên lưu CSV tổng, CSV từng chu kỳ, sự kiện, tiêu chí và kết quả; dùng `bench/heat_cycles.py` để chạy và `bench/analyze_heat_cycles.py` để kiểm tra dữ liệu, xuất đồ thị sau khi hoàn tất.

Trên Windows có thể mở [run_heat_test.cmd](run_heat_test.cmd). Script tự tắt sấy và dừng khi quá nhiệt, điện áp ngoài 23–25 V, mất liên lạc hoặc lỗi cảm biến; xem các ngưỡng và giới hạn bảo vệ trong [hướng dẫn test tự động](data/heat/README.md#điều-kiện-tự-dừng).

Firmware thí nghiệm thay thế firmware robot và luôn tắt nguồn motor (PC13/PC14). Xong thí
nghiệm phải nạp lại firmware robot.
