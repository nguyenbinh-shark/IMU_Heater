# 3. Quy trình thí nghiệm

## Thứ tự tổng thể

```
E0 kiểm tra phần cứng
 └─ E1 thử bước hở vòng ─┐
    E2 đặc tính quạt ────┴─> identify.py ─> mô hình đã nhận dạng
                                  └─> sim: tune.py --plant, evaluate.py --plant
                                        └─> tham số bộ điều khiển (tuned_params.json)
 E3a / E3b / E3c so sánh bộ điều khiển  ─> analyze_runs.py, replay.py
 E4 gyro theo nhiệt                       ─> analyze_gyro.py
```

**Quan trọng:** E3 đọc tham số bộ điều khiển từ `sim/results/tuned_params.json`. Phải chạy
lại `tune.py --plant` với mô hình đã nhận dạng **trước** E3. Sau đó không sửa file này nữa
cho tới khi xong E3: mọi lần chạy phải dùng cùng một bộ tham số. Mỗi lần chạy cũng chép lại
tham số đã dùng vào `meta.json` của nó.

`run_plan.py` kiểm tra hai điều trước khi chạy trên board thật (bỏ qua với `--fake`):
- **Duty hở vòng**: với mỗi lần chạy OPEN, ước tính nhiệt xác lập = 35 °C + 9,05 K × duty(%)
  theo lần thử bước 1 % ngày 22/10. Trên 55 °C thì từ chối, vì firmware ngắt ở 60 °C và lần
  fit đó chưa thấy mode nhiệt chậm của board.
- **Tham số `tuned`**: nếu `tuned_params.json` vẫn tối ưu trên mô hình giả định (không có
  `meta.plant_source`) thì từ chối. Mô hình giả định cho 1 % duty chỉ +5,3 K và chậm hàng phút,
  board thật +9 K với τ ≈ 15 s. Mô phỏng nhanh các bộ đã tune trên mô hình đo được cho dao
  động 1–4 K, đỉnh 41,6–45 °C. Chỉ dùng `--allow-assumed-tuning` cho thử nghiệm có chủ ý.

| TN | Thời gian máy (ước tính) | Có cần người trông |
|---|---|---|
| E0 | 15 phút | có |
| E1 | 3–4 h | không (sau khi khởi động) |
| E2 | 2 h | không |
| Nhận dạng + chỉnh lại bộ điều khiển | 30 phút | có |
| E3a | ~8 h | không, chạy qua đêm |
| E3b | ~14 h | không, chạy qua đêm |
| E3c | ~3 h | không |
| E4 | ~6 h | không, nhưng **không ai được chạm vào bàn** |

Thời gian làm nguội giữa các lần chạy mới chỉ là ước lượng. E0 và E1 sẽ cho số thật.

## Chuẩn bị mỗi phiên

1. Board đặt cố định trên bàn, quạt kẹp ở vị trí đánh dấu, nhiệt kế phòng ngoài luồng gió.
2. Nguồn bàn đặt đúng áp mà kế hoạch yêu cầu (`expect_vbat`). Script tự kiểm tra và dừng
   nếu lệch quá 0.5 V.
3. Board đã cấp điện và **để yên ít nhất 30 phút** (máy sấy tắt) trước khi chạy kế hoạch có
   làm nguội.
4. Ghi lại: nhiệt độ phòng, vị trí quạt, ghi chú bất thường. Script hỏi nhiệt độ phòng lúc
   bắt đầu.
5. Tắt chế độ ngủ của PC. Nếu PC ngủ, board mất heartbeat sau 5 s, tự về IDLE và lần chạy
   đó bị đánh dấu lỗi.

## Chạy

```bash
cd bench
python run_plan.py plans/E0_check.json --port COM7
python run_plan.py plans/E1_step_identification.json --port COM7 --vcal 1.012
```

Không có USB-UART thì dùng `--stlink` thay cho `--port`: cùng giao thức, đi qua SWD
(`bench/stlink_transport.py`). Lệnh được ghi vào hàng đợi lệnh RX của firmware; các dòng
G/C/I/E, kể cả ack, được đọc lại từ vòng đệm TX 4096 byte của firmware (`tx_buf`), khoảng 1 s
telemetry. Script đọc vòng đệm mỗi 0,1 s và sau mỗi lần chạy in khoảng nghỉ dài nhất giữa hai
lần đọc; nếu vượt khoảng 1 s thì có thể đã mất dòng (xem `t_ms` trong `G.csv`). Firmware trên
board phải trùng `firmware/build/imu_heater_rig.elf`, nếu không script từ chối chạy.

```bash
python run_plan.py plans/E3a_4fam_noFF_24V.json --stlink --room 26 --yes --seed 20261023
```

Mọi kế hoạch đều chạy thử được trên rig giả trước, không cần phần cứng:

```bash
python run_plan.py plans/E3a_4fam_noFF_24V.json --fake --speed 1000 --yes --repeats 1
```

Qua ST-Link, nếu đọc vòng đệm lỗi 3 lần liên tiếp thì transport tự khởi động lại OpenOCD
(`E,HOST_SWD,link restarted` trong log). Lần chạy đang dở khi mất link được ghi trạng thái
`host link: …` hoặc `host error: …` rồi chạy tiếp lần sau; hỏng hai lần liền thì dừng. Chạy tiếp một
phiên đã dừng, đúng seed và thứ tự, lấy lại mốc nghỉ:

```bash
python run_plan.py plans/E3a_4fam_noFF_24V.json --stlink --room 26 --yes \
    --resume ../data/<phiên> --start <chỉ số lần chạy, từ 0> --resume-reason "<lý do>"
```

Lần chạy lặp lại được lưu thành `<NN>_<id>_r<lần>_a2`, không ghi đè lần hỏng.

Trên Windows, `run_plan.py` giữ máy không tự ngủ trong lúc chạy board thật. Laptop chạy pin vẫn
phải cắm sạc: một phiên E3a dài khoảng 10 h.

Dữ liệu nằm ở `data/<thời_điểm>_<tên_kế_hoạch>/<NN>_<id>_r<lần>/`, mỗi lần chạy gồm:
`G.csv` (50 Hz), `C.csv` (mỗi lần cảm biến nhiệt cập nhật), `events.csv` (lệnh và phản hồi),
`meta.json` (cấu hình, tham số, trạng thái, `precondition_met`). Thư mục phiên có thêm
`session.json` (kèm `provenance`: sha256 của plan, file tham số và ELF, commit git và cờ có sửa
chưa commit) và `idle_reference.csv` (nhiệt IMU/MCU trong lúc lấy mốc nghỉ).

Các khóa tùy chọn của file kế hoạch: `tuned_file` (file tham số, tương đối với thư mục repo; mặc
định `sim/results/tuned_params.json`), `setup` (lệnh gửi trước `MODE`, ví dụ `"BOOST 0"`),
`r_heater_ohm` (ghi chú, dùng khi phân tích), `superseded_by` (plan cũ đã thay).

### Điều kiện bắt đầu mỗi lần chạy

Lần chạy kế tiếp bắt đầu khi đạt điều kiện trạng thái, không theo đồng hồ:

1. **Mốc nghỉ** (một lần mỗi phiên): máy sấy và quạt tắt, chờ cả IMU và MCU phẳng (độ dốc
   < 0.05 K/phút) trong `ref_window_s` (600 s ở các plan mới). Mốc là **trung bình** IMU và MCU
   trong cửa sổ đó. Bản cũ lấy một lần đọc sau 120 s phẳng: ngày 23/10, board vừa reset vẫn ấm
   dần nên mốc thấp hơn nền thật, và bước nguội trước lần chạy đầu không bao giờ đạt.
2. **Trước mỗi lần chạy**: quạt 100 % cho tới khi IMU về dưới mốc + 0.3 K và trung bình 60 s của
   MCU về dưới mốc + 0.3 K (cảm biến MCU nhảy theo bước ADC khoảng 0,4 K, nên không so từng lần
   đọc). Tắt quạt, chờ 60 s cho gió lặng, rồi chờ IMU phẳng và nằm trong ±0.3 K quanh mốc.

Nhiệt MCU dùng làm đại diện cho phần board: đảo IMU nguội nhanh hơn phần còn lại, nên chỉ
nhìn IMU sẽ bắt đầu khi board còn ấm. Tất cả ngưỡng nằm trong mục `precondition` của file
kế hoạch.

### Thứ tự ngẫu nhiên và số lần lặp

- `repeats: 3` nghĩa là 3 khối. Trong mỗi khối, thứ tự các cấu hình được xáo trộn (seed lưu
  trong `session.json`), để độ trôi nhiệt độ phòng trong ngày không trùng với một cấu hình
  nào.
- n = 3 đủ để báo trung bình ± độ lệch chuẩn, nhưng **không đủ cho kiểm định phi tham số**: với
  Mann–Whitney 3 lần so với 3 lần, p hai phía nhỏ nhất là 0,10, không bao giờ dưới 0,05. Muốn
  kiểm định thì cần ít nhất 4 lần (p nhỏ nhất 0,029); nên chạy 5 (`--repeats 5`, p nhỏ nhất
  0,008). Mô phỏng Monte Carlo cho hiệu ứng rất lớn giữa PI và HAC ở độ giật u, RMS xác lập và
  thời gian sẵn sàng (d > 5), nên 5 lần là đủ nếu board không ồn hơn mô phỏng nhiều.
- Lần chạy có trạng thái khác `ok` (lỗi board, mất liên lạc) bị loại khỏi thống kê, nhưng
  phải báo cáo số lần bị loại.

## Các thí nghiệm

### E0. Kiểm tra phần cứng (`E0_check.json`)

- **Làm gì**: 60 s nghỉ, 300 s duty 2 %, quạt 0.5 rồi 1.0.
- **Kiểm tra bằng tay**:
  - `G.csv` có đủ 50 dòng/s.
  - Nhiệt IMU tăng khi sấy.
  - Dòng nguồn tăng khoảng duty·V/R. Dùng con số này kiểm tra chéo R_heater.
  - Quạt quay.
  - Nhiệt IMU giảm khi bật quạt.
  - VCC_IN đo bằng đồng hồ: tính VCAL = V_đồng_hồ / V_board.
- **Đạt khi**: không có dòng `E,` nào, `n` ≈ 20 ở mọi dòng `G`.

### E1. Thử bước hở vòng: nhận dạng (`E1_step_identification.json`)

- **Làm gì**: 3 bước duty 0,5 / 1 / 1,5 %, mỗi bước 30 phút, cộng một bậc thang
  0,5→1,5→0,75→1,25 % (mỗi bậc 10 phút) để kiểm chứng. Quạt tắt.
- **Vì sao các mức này**: lần thử ngày 22/10 cho khoảng 9 K mỗi 1 % duty, τ ≈ 15 s. Kế hoạch cũ
  2 / 3,5 / 5 % sẽ xác lập khoảng 53 / 67 / 80 °C, vượt ngưỡng ngắt 60 °C. 1,5 % cho khoảng
  +14 K, còn dư cho mode chậm của board. 30 phút đủ thấy mode nhanh (vài τ trong 1 phút) và
  phần lớn mode chậm, mà nền board trôi khoảng 0,7 K trong 30 phút của phiên heat.
- **Phân tích** (từ thư mục gốc repo):
  ```bash
  python bench/identify_logs.py --fit data/<phiên>/00_* data/<phiên>/01_* data/<phiên>/02_* \
                                --val data/<phiên>/03_* data/heat/20261022_195804 --r-heater <Ω đo được>
  ```
  Script so sánh FOPDT, 2 nút và 3 nút, xuất hình, bảng LaTeX, `identified_params.json` và `report.md` vào
  `data/identified/<thời_điểm>/`. Nhận dạng sơ bộ chỉ từ log xung sấy ngày 22/10 đã có ở
  [data/identified/20261022_231653](../data/identified/20261022_231653/report.md): đường nhanh xác định tốt, còn từng
  tham số của đường chậm qua board thì không. Bước dài của E1 là để khẳng định đường chậm và hệ số khuếch đại tĩnh.
  Nên giữ phiên 20 chu kỳ làm dữ liệu kiểm chứng: mô hình fit trên bước dài phải dự đoán đúng cả xung ngắn.
- **Đưa vào bài**:
  - Hình đo so với mô hình cho cả 3 bước và bậc thang.
  - Bảng tham số với khoảng tin cậy, và mục khả năng nhận dạng (tham số nào không xác định được).
  - Fit % trên bộ fit và **bộ kiểm chứng**.
  - So sánh với FOPDT. Trên dữ liệu thật ngày 22/10, FOPDT đạt 89,5 % so với 93,6 % của mô hình 3 nút
    trên tập kiểm chứng: đó là lý do dùng mô hình grey-box.
- **Đạt khi**: fit % trên bộ kiểm chứng ≥ 90 %, phần dư không có xu hướng rõ.

### E2. Đặc tính quạt (`E2_fan.json`)

- **Làm gì**: duty cố định 1,5 % (trước là 3,5 %, sẽ xác lập khoảng 67 °C, quá ngưỡng ngắt).
  Sau khi xác lập, quạt 0.3 / 0.6 / 1.0, mỗi mức 10 phút, nghỉ 10 phút giữa các mức.
- **Phân tích**: đưa E2 vào cùng lần fit với E1 để có `k_fan`:
  ```bash
  python identify.py --fit <E1>/00_* <E1>/01_* <E1>/02_* <E2> --val <E1>/03_* --r-heater <Ω> --out ../data/identified
  ```
- **Lưu ý**: mô hình coi gió là tuyến tính, độ dẫn nhiệt đối lưu × (1 + k_fan·fan). Nếu ba mức
  quạt cho fit kém, nghĩa là gió không tuyến tính theo PWM; khi đó chỉ nên dùng một mức
  (0.6, chính là mức dùng trong E3).

### Sau E1 + E2: chỉnh lại bộ điều khiển trên mô hình thật

```bash
cd sim
python tune.py --plant ../data/identified/identified_params.json        # ~15 phút
python evaluate.py --plant ../data/identified/identified_params.json    # bảng + Monte Carlo
```

Kịch bản gió trong mô phỏng tự dùng 1 + k_fan·0.6, giống nhiễu của E3. Lưu lại
`results/tuned_params.json` cùng commit/ngày.

### Plan sửa lại ngày 23/10 (bốn họ của bài, không boost)

Bài so sánh bốn họ: PI, HAC-Δu (`HACpurePI4H`, CTRL 10), FC-Δu (`FuzzypurePI4H`, CTRL 11) và
HAC-u cơ bản (`HACpure`, CTRL 5), tham số đóng băng ở `sim/results/pure_pi4h_fc/tuned_params.json`.
Cần firmware **0.2.7** trở lên (bản trước đọc sai `CTRL 10/11`). Các plan cũ bên dưới (Vendor,
Fuzzy, HAC cũ) có khóa `superseded_by` và chỉ giữ để tham khảo.

| Plan | Nội dung | Trạng thái |
|---|---|---|
| `E3a_4fam_noFF_24V.json` | 4 họ, bản không FF, 24 V, 900 s, `BOOST 0`, 5 khối. Không quạt nên không có nhiễu gió | đang chạy từ 23/10 |
| `E3b_4fam_21V.json` | 4 họ × có/không FF ở 21 V cố định, 5 khối | cần nguồn chỉnh được |
| `E3c_HACdu_onboard_vs_pc.json` | HAC-Δu trên MCU (CTRL) và trên PC (EXT), 2 khối | sau E3a |
| `E4_gyro_HACdu.json` | như E4 bên dưới, dùng HAC-Δu | sau E3a, cần bàn không rung |

Kế hoạch phân tích E3a viết trước khi có số: [docs/10](10_E3a_phan_tich_dinh_truoc.md). Lệnh:

```bash
python analyze_runs.py <phiên E3a> --r-heater 47.1 --ref PI --paired HACpurePI4H
```

`--paired` ghi `config_paired.md`: hiệu trong khối (cấu hình trừ HAC-Δu), trung bình, khoảng tin
cậy 95 % theo t và từng hiệu. `runs_metrics.csv` có thêm `ctrl_n` (số mẫu DWT) và `c_max_gap_s`
(khoảng trống lớn nhất giữa hai dòng `C`, > 2 s là mất dòng).

### E3a. So sánh bộ điều khiển ở 24 V (`E3a_compare_24V.json`, plan cũ)

- **Cấu hình**: Vendor, PI+FF, Fuzzy+FF, HAC+FF. Ở 24 V thì (24/V)² ≈ 1, FF gần như không có
  tác dụng nên không cần chạy bản không FF.
- **Mỗi lần**: khởi động từ mốc nghỉ, điểm đặt 40 °C, quạt 0.6 từ giây 900 đến 1200, tổng
  1500 s.
- **Phân tích**:
  ```bash
  python analyze_runs.py <phiên E3a> --r-heater <Ω>
  python replay.py <phiên E3a> --plant ../data/identified/identified_params.json
  ```
  `analyze_runs.py` còn tính hai chỉ tiêu mà board thấy rõ nhất (docs/09, mục 3.5) trong 300 s
  trước nhiễu: `off_sp_frac` (tỉ lệ số đo khác điểm đặt) và `u_tv_per_min` (độ giật u, cùng định
  nghĩa với mô phỏng; với Vendor bị đếm thiếu vì Vendor chạy mỗi 1 ms còn dòng `C` chỉ có ở mỗi lần
  cảm biến cập nhật). `config_tests.md`: Mann–Whitney hai phía, chính xác khi mẫu nhỏ, của mỗi cấu
  hình so với `--ref` (mặc định PI+FF).
- **Đưa vào bài**:
  - Bảng trung bình ± độ lệch chuẩn: thời gian xác lập, vọt lố, sai số RMS xác lập, đỉnh nhiễu,
    năng lượng.
  - Thời gian tính từ DWT (`ctrl_us_median`, `ctrl_us_max`). Đây mới là số đo "HAC tính
    nhanh hơn Fuzzy" hợp lệ.
  - Hình nhiệt độ theo thời gian.
  - Bảng mô phỏng so với thực tế từ `replay.py`.

### E3b. Ảnh hưởng của bù áp pin ở 21 V (`E3b_compare_21V.json`, plan cũ)

- **Cấu hình**: Vendor, PI, PI+FF, Fuzzy, Fuzzy+FF, HAC, HAC+FF. Kịch bản như E3a.
- **Mục đích**: chứng minh FF giữ được chất lượng khi pin yếu. Nên so từng cặp có/không FF.
- **Lưu ý**: áp từ nguồn bàn là hằng, nên E3b kiểm tra *mức* áp thấp, không kiểm tra áp
  *thay đổi*. Áp thay đổi (sụt áp khi tải) chỉ có trong mô phỏng, trừ khi có nguồn lập
  trình được.

### E3c. Bộ điều khiển trên MCU so với trên PC (`E3c_onboard_vs_pc.json`, plan cũ)

- HAC+FF chạy bằng C trên MCU (CTRL) và bằng Python trên PC (EXT), mỗi chế độ 2 lần.
- Bản C đã được chứng minh trùng Python tới ~1e-6 (`tests/test_controllers_c.py`). E3c xác nhận
  điều đó trên phần cứng và cho phép dùng chế độ PC khi muốn thử bộ điều khiển mới mà không
  cần nạp lại firmware.

### E4. Gyro theo nhiệt độ (`E4_gyro.json`, bản mới `E4_gyro_HACdu.json`)

- **Bàn phải cứng, không rung. Không ai chạm vào bàn trong ~6 h.**
- **Làm gì**:
  1. `tco_staircase`: điểm đặt 35 → 40 → 45 → 50 °C, mỗi mức 20 phút. Nhiệt độ phòng phải
     dưới khoảng 30 °C để mức 35 °C điều khiển được.
  2. `static_heated`: giữ 40 °C trong 2 h.
  3. `static_unheated`: không sấy trong 2 h.
- **Phân tích**: `python analyze_gyro.py <phiên E4>`
  - **TCO**: độ dốc bias theo nhiệt, từng trục (°/s/K). So với datasheet (±0.015 °/s/K).
  - **Allan deviation** có sấy so với không sấy: ARW và bias instability.
  - **Cổng calib**: yaw trôi sau 600 s và 1800 s với các luật ±0.5 K×5, ±0.25 K×5,
    ±0.125 K×10, so với khởi động nguội không sấy.
- **Đưa vào bài**: đây là bằng chứng chính cho đóng góp C1 (sấy giúp định vị như thế nào).

## Đối chiếu với các đóng góp của bài

| Đóng góp | Bằng chứng | Nguồn |
|---|---|---|
| C1: tác động lên định vị | TCO, Allan, yaw trôi theo cổng calib | E4 |
| C2: PI / Fuzzy / HAC cho cảm biến chậm và áp pin | Bảng so sánh, FF có/không, thời gian tính | E3a, E3b; mô phỏng Monte Carlo |
| C3: sấy chủ động so với bù nhiệt bằng mô hình | Đường bias(T) từ E4 dùng để bù offline cho log không sấy, so độ trôi với log có sấy | E4 (phân tích bổ sung, chưa có script) |
| C4: mô hình nhiệt đã nhận dạng | Fit % fit/kiểm chứng, so với FOPDT, mô phỏng so với thực tế vòng kín | E1, E2, replay |

## Những gì chưa kiểm chứng

- Firmware build sạch nhưng **chưa chạy trên board thật**. E0 là lần kiểm tra đầu tiên. Cần
  đặc biệt xem: chip ID BMI088, thang đo VCC_IN, nhiệt MCU (ADC3), PWM quạt.
- Bộ script đã chạy trọn với rig giả (`tests/test_bench_fake.py`), và trên dữ liệu giả thì
  `identify.py` tìm lại tham số đúng trong ~1–2 % (riêng r_hi ~11 %). Dữ liệu thật sẽ có
  nhiễu và sai mô hình mà rig giả không có.
- Ánh xạ quạt → hệ số gió đang giả định tuyến tính.
