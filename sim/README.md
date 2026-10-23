# Mô phỏng hệ thống sấy IMU (DM-MC02 / BMI088)

Khung mô phỏng để thiết kế và so sánh bộ điều khiển nhiệt cho IMU trên mạch DM-MC02:
baseline của hãng, PI, Fuzzy (Mamdani) và HAC (đại số gia tử), mỗi bộ chạy có và không có
bù áp pin (FF).

> **Tham số nhiệt mặc định trong `plant.py` là giá trị GIẢ ĐỊNH.** Số liệu trong `results/`
> hiện tune và đánh giá trên mô hình nhận dạng **sơ bộ** từ log ngày 22/10
> (`data/identified/20261022_231653`): đường nhanh vùng sấy → IMU đã xác định, còn đường chậm
> qua board (ảnh hưởng yaw_drift_deg) và hệ số quạt (kịch bản gió) vẫn chưa. Sau E1, E2
> (`docs/03_quy_trinh_thi_nghiem.md`) chạy lại với `--plant` trước khi đưa vào bài báo.

## Chạy

```bash
pip install numpy scipy matplotlib
python tune.py          # tối ưu tham số, ~25 phút trên 8 nhân -> results/tuned_params.json
python evaluate.py      # danh nghĩa + Monte Carlo -> results/summary.md, *.csv, figures/
python tune.py --quick  # chạy thử nhanh

# sau khi nhận dạng trên board (bench/identify_logs.py):
python tune.py     --plant ../data/identified/<thời_điểm>/identified_params.json
python evaluate.py --plant ../data/identified/<thời_điểm>/identified_params.json
python fig_controllers.py   # hình mặt điều khiển HAC/FC + bảng tham số -> results/paper/
```

**So sánh chỉ các bộ điều khiển, không boost.** Mọi bộ khởi động từ u = 0, đúng như E3 trên
board (`run_plan.py` không gửi `BOOST`). Lý do: công suất bị chặn 5 %, nên xa điểm đặt bộ nào
cũng bão hòa ở u = 1 giống boost; boost lại làm thay luôn pha giảm công suất khi gần 40 °C, là
phần duy nhất các bộ khác nhau. Khi tune có boost (lượt ngày 23/10 sáng), chi phí bị vọt lố của
boost chiếm khoảng 1,26 trên tổng 1,33–1,41 và các bộ gần như hòa.

`--boost` vẫn còn cho bài toán ứng dụng (khởi động nhanh trên robot): khi đó mọi bộ khởi động bằng
boost như firmware, `evaluate.py` tự lấy cấu hình boost từ `tuned_params.json`. Boost dùng mô hình
bậc nhất (M1) lưu cùng file nhận dạng, đúng thuật toán `firmware/App/boost.c`
(`tests/test_boost_c.py` so hai bản). Bộ của hãng luôn chạy như code gốc, không boost.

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
| `fig_controllers.py`, `paper_style.py` | Hình mặt điều khiển HAC/FC và bảng tham số cho bài (kiểu IEEE) |
| `pareto.py` | Tune lại mỗi bộ với ràng buộc thời gian sẵn sàng calib ≤ R: đánh đổi khởi động/giữ nhiệt |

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
- Thanh ghi nhiệt đọc nhiệt độ lõi IMU trễ `sensor_delay` giây (nội suy giữa các bước 0,32 s).
  Với `--plant`, giá trị lấy từ trễ L đã nhận dạng (`delay_s`, 0,29 s); mặc định 0. Trễ áp như
  nhau cho mọi bộ và giữ nguyên trong Monte Carlo. Thiếu trễ, mô phỏng thiên vị bộ phản hồi
  nhanh: bộ HAC tune có boost, chạy không boost, dao động 0,30 K RMS khi có trễ so với 0,04 K khi không.
- Độ trôi zero-rate của gyro theo nhiệt (TCO) ±0.015 °/s/K, giá trị điển hình (datasheet, bảng gyro).
- Code hãng `CtrBoard-H7_IMU_TempCtrl`: KP=100, KI=50, KD=10, MAX_OUT=500 trên ARR=10000, nên duty tối đa là 5%.
- Mạch sấy: dãy điện trở lấy từ VCC_IN, MOSFET Q9, PWM TIM3_CH4 (PB1).
- Dãy sấy theo sơ đồ: R77–R84, R88, R89, mỗi con 470 Ω/0402/1 %, song song, nên R_heater = 47 Ω:
  12,3 W ở 24 V duty 100 %, 0,61 W ở mức chặn 5 %. Khi đó mỗi điện trở tỏa trung bình 61 mW, bằng định mức
  1/16 W thường gặp của điện trở 0402; nhiều khả năng đây là lý do code hãng chặn ở 5 %. File
  `identified_params.json` mang giá trị này; mặc định `PlantParams` vẫn là bộ giả định cũ.

**Giả định (phải thay):**
- Mặc định `PlantParams`: R_heater = 28.8 Ω (20 W ở 24 V với duty 100 %, 1 W ở mức chặn 5 %), lệch sơ đồ.
- Mọi giá trị C và R, P_self = 0.5 W, V_nom = 24 V.
- Diễn giải MAX_OUT là giới hạn công suất bảo vệ điện trở. Khi bật FF, giới hạn được giữ
  theo công suất (0,61 W với R = 47 Ω) chứ không theo duty. Firmware có thêm trần cứng duty 7 %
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
| Fuzzy | PI dạng gia số (u += Ku·f). Mamdani: 7×7 luật Macvicar-Whelan, MF tam giác, min/max, trọng tâm trên 201 điểm. θ_in co giãn hai phía tâm nhãn đầu vào; θ_out nhân giá trị giải mờ với một hệ số mỗi phía | log Ke, log Kd, log Ku, γ_in, γ_out, θ_in, θ_out |
| Fuzzy thuần (`Fuzzypure`) | Dạng vị trí u = f(e, ė), **không hệ số khuếch đại**: e ∈ [−15, 15] K, ė ∈ [−3, 3] K/s đổi tuyến tính sang [0, 1], đầu ra trên [0, 1] là u. Cùng bảng luật, Mamdani trọng tâm. Mỗi biến: θ (vị trí nhãn giữa), γ (độ dồn nhãn về giữa). Không có tích phân | θ_e, γ_e, θ_d, γ_d, θ_u, γ_u |
| HAC thuần (`HACpure`) | Như Fuzzy thuần nhưng mỗi biến có đại số gia tử riêng (θ = fm(c−) đặt W, α = μ(L)); chỉ tune mặt điều khiển | θ_e, α_e, θ_d, α_d, θ_u, α_u |
| Fuzzy / HAC thuần gia số (`FuzzypurePI`, `HACpurePI`) | u += Δu(e, ė), không hệ số khuếch đại. Miền cố định bất đối xứng theo vật lý: e ∈ [−5, 15] K, ė ∈ [−3, 1] K/s, Δu ∈ [−1, 1] mỗi lần cập nhật. θ suy từ miền (phần miền dưới 0: 0,25; 0,75; 0,5) để sai số 0, tốc độ 0 và Δu = 0 nằm đúng nhãn W: không lệch xác lập (phép cộng dồn là khâu tích phân, nguyên lý mô hình nội). Bản dạng vị trí không có tích phân nên lệch khi tải đổi (lệch −0,7 K ở môi trường 15 °C) | HAC: α_e, α_d, α_u; FC: γ_e, γ_d, γ_u |
| `FuzzypurePI15`, `HACpurePI15` | Như trên nhưng 15 nhãn mỗi biến, bảng luật 15×15 cùng kiểu sat(i + j). HAC: thêm một tầng gia tử (VVc, LVc, VLc, LLc), giá trị ngữ nghĩa vẫn tính từ cùng θ, α (`hedge_semantics_deep`): mịn hơn quanh W mà không thêm tham số. FC: 15 hàm liên thuộc, tâm từ cùng γ | như trên (3) |
| HAC | Cùng khung PI gia số và cùng bảng luật. Định lượng ngữ nghĩa 7 nhãn {Vc-, c-, Lc-, W, Lc+, c+, Vc+}, nội suy song tuyến trên mặt ngữ nghĩa. θ = fm(c−) đặt W giữa [0, 1]: θ ≠ 0,5 cho hai phía rộng khác nhau | log Ke, log Kd, log Ku, α_in, α_out, θ_in, θ_out |

- Fuzzy và HAC dùng cùng bộ ước lượng de/dt: hệ số góc bình phương tối thiểu của 4 mẫu gần
  nhất. Không dùng sai phân thô, vì với bước 0.125 K và chu kỳ 1.28 s thì sai phân gần như
  luôn bằng 0.
- Khi γ = 1, α = 0.5 và θ = 0.5, cả Fuzzy và HAC đều suy biến về PI tuyến tính dạng gia số.
  Phần phi tuyến đến từ γ hoặc α; θ thêm bất đối xứng, phù hợp với máy sấy chỉ sấy được, không
  làm lạnh được (lên tới khoảng 3 K/s khi sấy hết công suất, nguội tự nhiên khoảng 0,5 K/s). Mỗi bộ có 7 tham số; sai số 0
  luôn rơi đúng nhãn W và cho đầu ra 0, nên θ không tạo sai số xác lập.

**Lưu ý khi viết bài:**
- Fuzzy loại Sugeno bậc 0 (AND = tích, MF tam giác phân hoạch đơn vị) **tương đương toán
  học** với nội suy song tuyến trên lưới, tức cùng cấu trúc với HAC. Vì vậy kết luận "HAC
  tính nhanh hơn Fuzzy" chỉ đúng khi so với Mamdani + trọng tâm. Phải ghi rõ biến thể Fuzzy
  đang so sánh.
- Thời gian tính bằng Python chỉ mang tính tham khảo. Số đưa vào bài phải đo bằng bản C trên
  STM32 với bộ đếm chu kỳ DWT (`User/Bsp/bsp_dwt.c`).

## Quy trình so sánh công bằng

- Một bộ tối ưu chung (`differential_evolution`), cùng seed, cùng **quần thể 50 cá thể** (không
  nhân theo số tham số) và 60 thế hệ, không dừng sớm: mọi bộ điều khiển được đúng 3050 lần đánh
  giá hàm chi phí, dù PI chỉ có 2 tham số còn Fuzzy và HAC có 7. Cùng hàm chi phí, cùng kịch bản TRAIN.
- Mỗi cấu hình có FF và không FF được tối ưu riêng.
- Hàm chi phí: ITAE chuẩn hóa (đơn vị K) cộng phạt vọt lố, tính trên nhiệt độ thật của lõi
  IMU, không tính trên giá trị đo.
- Vọt lố trong hàm chi phí là đỉnh của T − 40 trước nhiễu, **kể cả lúc xác lập**. Với cảm biến
  0,125 K, bộ có tích phân đứng yên ở bất kỳ đâu trong ô mà cảm biến đọc 40,000, nên chi phí gốc
  phạt cả độ lệch vài phần trăm kelvin mà cảm biến không thấy, và bộ 7 tham số học được cách đứng
  ngay dưới 40 để né phạt. `--os-deadband 0.0625` (nửa bước đo) chỉ phạt phần cảm biến thấy
  được; kết quả để riêng bằng `--results` (vd. `results/os_deadband/`). Phân tích: `docs/09`.
- ITAE gần như không phạt pha khởi động, nên một điểm tune không nói gì về thời gian sẵn sàng.
  `pareto.py` tune lại với ràng buộc thời gian sẵn sàng ≤ R cho nhiều R.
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
| ready_s | Cổng calib: 10 mẫu đo liên tiếp (12,8 s) đều trong ±0.5 K và lệch nhau không quá 0.125 K (1 LSB), tức nhiệt độ đã đứng yên, thì khóa bias gyro. Cổng cũ (5 mẫu trong ±0.5 K) khóa cả lúc nhiệt độ còn đang lên hoặc đang ở đỉnh vọt lố. Cùng luật với `bench/metrics.py` |
| yaw_drift_deg | max\|∫ TCO·(T(t) − T(t_ready)) dt\| trong 600 s sau lúc khóa bias. Đây là yaw trôi do nhiệt tiếp tục thay đổi sau khi đã calib. Cửa sổ cố định; không đủ 600 s thì để trống. Trung bình Monte Carlo chỉ lấy trên các lần chạy mà mọi bộ đều có số, để không bộ nào né được các ca khó |

## Thay tham số sau khi nhận dạng

Quy trình đầy đủ ở `docs/03_quy_trinh_thi_nghiem.md`. Tóm tắt: chạy E1 (thử bước) và E2
(quạt) bằng `bench/run_plan.py`, nhận dạng bằng `bench/identify.py` (ra
`identified_params.json`), rồi chạy lại `tune.py --plant ...` và `evaluate.py --plant ...`.
Không cần sửa `PlantParams` bằng tay.
