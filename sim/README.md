# Mô phỏng hệ thống sấy IMU (DM-MC02 / BMI088)

Khung mô phỏng để thiết kế và so sánh bộ điều khiển nhiệt cho IMU trên mạch DM-MC02:
baseline của hãng, PI, Fuzzy (Mamdani) và HAC (đại số gia tử), mỗi bộ chạy có và không có
bù áp pin (FF).

> **Tham số nhiệt mặc định trong `plant.py` là giá trị GIẢ ĐỊNH.** Số liệu trong `results/`
> hiện chỉ dùng để kiểm tra phương pháp, chưa được đưa vào bài báo. Sau khi nhận dạng trên
> board (E1, E2 trong `docs/03_quy_trinh_thi_nghiem.md`), chạy lại với `--plant`.

## Chạy

```bash
pip install numpy scipy matplotlib
python tune.py          # tối ưu tham số, ~10-15 phút trên 8 nhân -> results/tuned_params.json
python evaluate.py      # danh nghĩa + Monte Carlo -> results/summary.md, *.csv, figures/
python tune.py --quick  # chạy thử nhanh

# sau khi nhận dạng trên board (bench/identify.py):
python tune.py     --plant ../data/identified/identified_params.json
python evaluate.py --plant ../data/identified/identified_params.json
```

Với `--plant`, kịch bản gió dùng hệ số 1 + k_fan·0.6, giống nhiễu quạt của thí nghiệm E3.

## File

| File | Nội dung |
|---|---|
| `plant.py` | Mô hình nhiệt 3 nút, cảm biến BMI088, ánh xạ u -> duty -> công suất (có/không FF) |
| `controllers.py` | Vendor, PI, Fuzzy Mamdani PI, HAC PI, bộ ước lượng tốc độ đổi nhiệt |
| `scenarios.py` | Kịch bản; tách tập TRAIN (dùng để tối ưu) và TEST (chỉ dùng để đánh giá) |
| `sim.py` | Vòng mô phỏng kín, chỉ tiêu, hàm chi phí |
| `tune.py` | Differential evolution, cùng cấu hình cho mọi bộ điều khiển |
| `evaluate.py` | Bảng chỉ tiêu, Monte Carlo, thời gian tính, hình |

## Mô hình

Ba nút nhiệt: vùng sấy *h* (điện trở + đồng), lõi IMU *i*, phần còn lại của board *b*,
cộng thêm môi trường *a*:

```
C_h dT_h/dt = P_heat − (T_h−T_i)/R_hi − k_air (T_h−T_a)/R_ha − (T_h−T_b)/R_hb
C_i dT_i/dt = (T_h−T_i)/R_hi
C_b dT_b/dt = P_self + (T_h−T_b)/R_hb − k_air (T_b−T_a)/R_ba
P_heat = duty · V_in² / R_heater
```

`k_air` nhân vào độ dẫn nhiệt đối lưu để mô phỏng gió hoặc quạt. Mỗi bước rời rạc hóa
chính xác (ZOH, `expm`).

**Lấy từ tài liệu (có nguồn):**
- Cảm biến nhiệt BMI088 cập nhật mỗi 1.28 s, độ phân giải 0.125 K/LSB (datasheet BST-BMI088-DS001, mục 5.3.7).
- Độ trôi zero-rate của gyro theo nhiệt (TCO) ±0.015 °/s/K, giá trị điển hình (datasheet, bảng gyro).
- Code hãng `CtrBoard-H7_IMU_TempCtrl`: KP=100, KI=50, KD=10, MAX_OUT=500 trên ARR=10000, nên duty tối đa là 5%.
- Mạch sấy: dãy điện trở lấy từ VCC_IN, MOSFET Q9, PWM TIM3_CH4 (PB1).

**Giả định (phải thay):**
- R_heater = 28.8 Ω, tức 20 W ở 24 V với duty 100%, và 1 W ở mức chặn 5%.
- Mọi giá trị C và R, P_self = 0.5 W, V_nom = 24 V.
- Diễn giải MAX_OUT là giới hạn công suất bảo vệ điện trở. Khi bật FF, giới hạn được giữ
  theo công suất (1 W) chứ không theo duty. Firmware có thêm trần cứng duty 7 %
  (`duty_abs`); mô phỏng áp dụng y hệt (`heater_power` = `firmware/App/heater_map.h`).

## Bộ điều khiển

Mọi bộ đều xuất u ∈ [0, 1], là tỉ lệ của công suất tối đa cho phép. `plant.heater_power`
đổi u thành duty:
- Không FF: duty = u · 5%. Công suất thực tụt theo (V_in/24)² khi pin xả.
- Có FF: duty = u · 5% · (24/V_in)². Công suất luôn bằng u · 1 W ở mọi mức áp.

| Bộ | Cấu trúc | Tham số tối ưu |
|---|---|---|
| Vendor | Chép đúng code hãng, chạy ở mỗi lần gọi (giả lập ngắt data-ready). Phần "I" là tổng 3 sai số gần nhất nên thực chất là P, có sai số xác lập | không tối ưu |
| PI | Dạng vị trí, chống bão hòa back-calculation (Tt = Ti), lấy mẫu theo chu kỳ 1.28 s | log Kp, log Ti |
| Fuzzy | PI dạng gia số (u += Ku·f). Mamdani: 7×7 luật Macvicar-Whelan, MF tam giác, min/max, trọng tâm trên 201 điểm | log Ke, log Kd, log Ku, γ_in, γ_out |
| HAC | Cùng khung PI gia số và cùng bảng luật. Định lượng ngữ nghĩa 7 nhãn {Vc-, c-, Lc-, W, Lc+, c+, Vc+}, θ = 0.5, nội suy song tuyến trên mặt ngữ nghĩa | log Ke, log Kd, log Ku, α_in, α_out |

- Fuzzy và HAC dùng cùng bộ ước lượng de/dt: hệ số góc bình phương tối thiểu của 4 mẫu gần
  nhất. Không dùng sai phân thô, vì với bước 0.125 K và chu kỳ 1.28 s thì sai phân gần như
  luôn bằng 0.
- Khi γ = 1 và α = 0.5, cả Fuzzy và HAC đều suy biến về PI tuyến tính dạng gia số. Phần
  phi tuyến chỉ đến từ γ và α. Mỗi bộ có đúng 5 tham số.

**Lưu ý khi viết bài:**
- Fuzzy loại Sugeno bậc 0 (AND = tích, MF tam giác phân hoạch đơn vị) **tương đương toán
  học** với nội suy song tuyến trên lưới, tức cùng cấu trúc với HAC. Vì vậy kết luận "HAC
  tính nhanh hơn Fuzzy" chỉ đúng khi so với Mamdani + trọng tâm. Phải ghi rõ biến thể Fuzzy
  đang so sánh.
- Thời gian tính bằng Python chỉ mang tính tham khảo. Số đưa vào bài phải đo bằng bản C trên
  STM32 với bộ đếm chu kỳ DWT (`User/Bsp/bsp_dwt.c`).

## Quy trình so sánh công bằng

- Cùng bộ tối ưu (`differential_evolution`, cùng seed, maxiter và popsize), cùng hàm chi
  phí, cùng kịch bản TRAIN.
- Mỗi cấu hình có FF và không FF được tối ưu riêng.
- Hàm chi phí: ITAE chuẩn hóa (đơn vị K) cộng phạt vọt lố, tính trên nhiệt độ thật của lõi
  IMU, không tính trên giá trị đo.
- Đánh giá trên cả TEST, là các kịch bản bộ tối ưu chưa thấy. Thêm Monte Carlo: mỗi tham
  số nhiệt ±20% và pha lấy mẫu cảm biến ngẫu nhiên.

## Kịch bản

| Tên | Tập | Mô tả |
|---|---|---|
| cold_start_25 | TRAIN | Khởi động nguội, 25 °C, 24 V, 15 phút |
| battery_sag | TRAIN | Pin 25.2 V tụt dần còn 21 V; từ phút 10 có sụt áp tải −3 V trong 15 s, lặp mỗi 2 phút |
| airflow | TRAIN | Gió ×2.5 từ phút 10 đến phút 20 |
| cold_start_15 / cold_start_30 | TEST | Khởi động nguội ở 15 °C và 30 °C |
| ambient_drop | TEST | Môi trường giảm 25 °C xuống 15 °C ở phút 10 (τ = 120 s) |
| cold_low_battery | TEST | 15 °C, pin 21 V |

Điểm đặt là 40 °C. Ở 35 °C môi trường, board tự nóng đã đạt khoảng 40 °C (theo tham số
giả định), nên điểm đặt phải cao hơn nhiệt độ tự nóng lớn nhất của board.

## Chỉ tiêu

| Chỉ tiêu | Định nghĩa |
|---|---|
| settle_s | Thời điểm đầu tiên mà từ đó trở đi \|T−40\| ≤ 0.5 K, tính tới lúc có nhiễu hoặc hết kịch bản |
| overshoot_K | Vượt điểm đặt lớn nhất trước lúc có nhiễu |
| ss_mean_K, ss_rms_K | Trung bình và RMS sai số trong 300 s trước nhiễu, hoặc 300 s cuối |
| dist_max_K, dist_rms_K | Sai số lớn nhất và RMS sau khi có nhiễu |
| energy_Wh | Năng lượng sấy |
| ready_s | Cổng firmware: 5 mẫu đo liên tiếp trong ±0.5 K thì khóa bias gyro |
| yaw_drift_deg | max\|∫ TCO·(T(t) − T(t_ready)) dt\| trong 600 s sau lúc khóa bias. Đây là yaw trôi do nhiệt tiếp tục thay đổi sau khi đã calib. Cửa sổ cố định để bộ nào khóa muộn không được lợi; không đủ 600 s thì để trống |

## Thay tham số sau khi nhận dạng

Quy trình đầy đủ ở `docs/03_quy_trinh_thi_nghiem.md`. Tóm tắt: chạy E1 (thử bước) và E2
(quạt) bằng `bench/run_plan.py`, nhận dạng bằng `bench/identify.py` (ra
`identified_params.json`), rồi chạy lại `tune.py --plant ...` và `evaluate.py --plant ...`.
Không cần sửa `PlantParams` bằng tay.
