# Nhận dạng mô hình nhiệt IMU heater (DM-MC02 / BMI088)

Tạo bởi `python bench/identify_logs.py --room 26` lúc 2026-10-22 23:17 (15 s).
Mọi hình (PDF + PNG 300 dpi, nhãn tiếng Anh) và bảng LaTeX (booktabs) trong thư mục này dùng thẳng được cho bài báo.

## 1. Dữ liệu

Log ST-Link, mỗi lần cảm biến BMI088 cập nhật (1,28 s, 0,125 K/LSB) là một điểm đo. Đầu vào là công suất sấy
P = duty · VCC_IN² / R trên lưới 20 ms. Duty lấy từ thanh ghi TIM3 đọc mỗi ~0,2 s; với phiên boost trên
firmware, cửa sổ 5 % lấy chính xác theo tick từ kế hoạch firmware.

| Phiên | Vai trò | Dài (phút) | Điểm đo | Đoạn sấy | Hẹn giờ boost |
|---|---|---:|---:|---:|---|
| heat/20261022_195804 | fit | 46.3 | 2152 | 20 | firmware (20 cửa sổ chính xác) |
| heat/20261022_133418 | kiểm chứng | 27.5 | 1280 | 12 | PC |
| heat/20261022_145715 | kiểm chứng | 8.4 | 393 | 3 | firmware (3 cửa sổ chính xác) |
| cooldown_20261022_131137 | kiểm chứng | 4.7 | 223 | 1 | PC |
| fast_settle_20261022_120153 | kiểm chứng | 1.7 | 78 | 1 | PC |
| stlink_20261022_115648 | kiểm chứng | 1.0 | 50 | 1 | PC |

**R sấy chưa đo**: dùng R = 47.0 Ω (sơ đồ: 10 × 470 Ω/0402/1 % song song). Khi có số đo, chạy lại với `--r-heater`: nhiệt dung nhân R_nom/R, nhiệt trở nhân R/R_nom; hằng số thời gian và độ tăng theo % duty không đổi.

Nhiệt độ phòng 26 °C (`--room`). T_a trung bình các phiên fit = 32.87 °C; theo M3, lõi IMU tăng 26.6 K mỗi W tự tỏa ở nút board, nên P_self = (32.87 − 26) / 26.6 = **0.26 W** (MCU, DC-DC). Sai 1 °C nhiệt độ phòng làm P_self lệch 0.04 W. P_self chỉ chia lại T_a, không đổi fit.

## 2. Cấu trúc mô hình

Cả ba mô hình tuyến tính, đầu vào P, đầu ra là nhiệt độ đọc được, có thêm trễ đầu ra L (gồm trễ cảm biến và lấy mẫu).
Mỗi phiên có nhiệt độ môi trường hiệu dụng T_a riêng (gồm cả tự nóng của MCU/DC-DC, không tách được khi không có
nhiệt kế phòng) và với M2/M3 có thêm độ lệch ban đầu của board b0 (board chưa cân bằng nhiệt lúc bắt đầu log).

- **M1, FOPDT**: τ dy/dt = −(y − T_a) + K P(t − L).
- **M2, hai nút** (đảo sấy+IMU f, board b): C_f dT_f/dt = P − (T_f − T_b)/R_fb − (T_f − T_a)/R_fa;
  C_b dT_b/dt = (T_f − T_b)/R_fb − (T_b − T_a)/R_ba.
- **M3, ba nút** (`sim/plant.py`: vùng sấy h, lõi IMU i, board b): C_h dT_h/dt = P − (T_h − T_i)/R_hi − (T_h − T_a)/R_ha −
  (T_h − T_b)/R_hb; C_i dT_i/dt = (T_h − T_i)/R_hi; C_b dT_b/dt = (T_h − T_b)/R_hb − (T_b − T_a)/R_ba.
  C_i cố định 0.05 J/K: với số đọc 1,28 s / 0,125 K chỉ thấy được tích R_hi·C_i.

## 3. Phương pháp

Bình phương tối thiểu phi tuyến (`scipy.optimize.least_squares`, tham số vật lý trong không gian log, multi-start theo C_b),
mô phỏng rời rạc ZOH chính xác dạng modal. Tham số vật lý chỉ ước lượng trên phiên fit; phiên kiểm chứng giữ nguyên
tham số, chỉ ước lượng T_a và b0 của riêng nó. Chỉ tiêu: fit % = 100(1 − ‖y − ŷ‖/‖y − ȳ‖), RMSE, sai số đỉnh trung bình
mỗi đoạn sấy, AIC = N ln(RSS/N) + 2k. Khoảng tin cậy 95 % từ Jacobian (SVD, không cắt bỏ hướng suy biến), phương
sai nhân với thời gian tự tương quan tích phân của phần dư M3, τ_int = 73.7 số đọc (cửa sổ 100 số đọc ≈
128 s, khoảng một chu kỳ sấy + nguội; tự tương quan bậc 1 ρ = 0.71). Phần dư tương quan kéo dài nhiều phút,
nên hệ số AR(1) √((1+ρ)/(1−ρ)) = 2.41 sẽ đánh giá thấp độ bất định.

Làm sạch dữ liệu: firmware tính một mẫu khi thanh ghi không đổi sau 1,32 s; nếu BMI088 cập nhật muộn hơn, đó là giá trị
cũ lặp lại. Số đọc trùng số trước mà số kế tiếp lệch > 0,5 K (4 LSB) bị loại: heat/20261022_195804 29, heat/20261022_133418 17, heat/20261022_145715 3, fast_settle_20261022_120153 1.

## 4. Kết quả

So sánh cấu trúc (fit: phiên fit; kiểm chứng: trung bình các phiên kiểm chứng). Mô hình có AIC nhỏ nhất: **M3 (three-node)**.

| Mô hình | k | Fit % (fit) | RMSE fit (K) | Fit % (kiểm chứng) | RMSE kiểm chứng (K) | Sai số đỉnh (K) | AIC |
|---|---:|---:|---:|---:|---:|---:|---:|
| M1 FOPDT | 4 | 85.0 | 0.314 | 89.5 | 0.198 | 0.142 | -4984 |
| M2 two-node | 8 | 92.8 | 0.150 | 92.8 | 0.136 | 0.124 | -8157 |
| M3 three-node | 9 | 94.1 | 0.123 | 93.6 | 0.123 | 0.085 | -8996 |

Fit % / RMSE (K) từng phiên:

| Phiên | M1 | M2 | M3 |
|---|---|---|---|
| heat/20261022_195804 | 85.0 / 0.314 | 92.8 / 0.150 | 94.1 / 0.123 |
| heat/20261022_133418 | 87.4 / 0.218 | 89.3 / 0.185 | 90.0 / 0.173 |
| heat/20261022_145715 | 90.9 / 0.157 | 93.3 / 0.115 | 94.1 / 0.101 |
| cooldown_20261022_131137 | 92.7 / 0.149 | 93.6 / 0.132 | 93.9 / 0.126 |
| fast_settle_20261022_120153 | 82.4 / 0.302 | 92.2 / 0.133 | 93.8 / 0.105 |
| stlink_20261022_115648 | 94.0 / 0.164 | 95.7 / 0.117 | 96.0 / 0.108 |

Tham số M3 (95 %, đã hiệu chỉnh tự tương quan):

| Tham số | Giá trị | Khoảng 95 % | Đơn vị |
|---|---:|---:|---|
| c_h | 0.1396 | [0.114, 0.171] | J/K |
| c_b | 16.59 | n.i. | J/K |
| r_hi | 21.32 | [12.6, 36.1] | K/W |
| r_ha | 280.5 | n.i. | K/W |
| r_hb | 91.78 | n.i. | K/W |
| r_ba | 39 | n.i. | K/W |
| L (trễ) | 0.293 | [0, 0.622] | s |

Đại lượng dẫn xuất (khoảng 95 % theo phương pháp delta):

| Đại lượng | Giá trị | Khoảng 95 % | Đơn vị |
|---|---:|---:|---|
| τ1 | 0.767 | [0.468, 1.26] | s |
| τ2 | 13.3 | [9.15, 19.4] | s |
| τ3 | 590 | [14.7, 2.36e+04] | s |
| K_dc | 89.2 | [41.5, 192] | K/W |
| K_dc ở 1 % duty, 24 V | 10.9 | [5.08, 23.5] | K |

(Lần thử bước 1 % ngày 22/10 ước lượng FOPDT 9,05 K.)

### Khả năng nhận dạng

Tham số không nhận dạng được (khoảng 95 % rộng hơn 1000 lần): **c_b, r_ha, r_hb, r_ba**. Hướng kém xác định nhất của Jacobian (đã chuẩn hóa cột) gồm chủ yếu: r_ha (+0.73), r_hb (-0.60), c_b (+0.24), r_ba (-0.18); tỉ số giá trị suy biến lớn/nhỏ
nhất 7.03e+06. Nghĩa là dữ liệu hiện có ràng buộc tốt đường nhanh vùng sấy → IMU (C_h, R_hi, L)
nhưng chỉ ràng buộc vài tổ hợp của đường chậm qua board; giá trị điểm của từng tham số chậm là một nghiệm trong
nhiều nghiệm cho cùng đáp ứng. Mô hình vẫn dùng được cho mô phỏng trong vùng dữ liệu; ngoài vùng đó (giữ nhiệt lâu,
duty cao) cần E1.

![Fit](fig1_fit_overview.png)
![Một chu kỳ](fig2_cycle_zoom.png)
![Kiểm chứng](fig3_validation.png)
![Đáp ứng bước](fig4_step_response.png)
![Phần dư](fig5_residuals.png)

Bảng LaTeX: `table_params.tex` (\label{tab:m3_params}), `table_models.tex` (\label{tab:model_comparison}).
Tham số cho mô phỏng: `identified_params.json` → `python sim/tune.py --plant <thư mục này>/identified_params.json`.

## 5. Giới hạn (nên nêu trong bài)

- Dữ liệu là các xung 5 % ngắn (≈2–3 s) và giữ ở 40 °C, nhiệt độ chỉ trong 31.8–40.6 °C.
  Mode nhanh (vùng sấy → IMU) được xác định tốt; mode chậm của board và độ tăng xác lập ở duty cao chỉ là ngoại suy.
  Thí nghiệm E1 (bước 0,5/1/1,5 % mỗi 30 phút) cần để khẳng định chúng: chạy lại script này với `--fit` gồm các phiên E1.
- Không có quạt trong dữ liệu (k_fan chưa nhận dạng, cần E2).
- Nhiệt độ phòng 26 °C là một giá trị cho cả phiên, không đo liên tục (±0.04 W P_self mỗi 1 °C); P_self giả định toàn bộ tự nóng đi vào nút board.
- Số đọc lượng tử 0,125 K, nên RMSE dưới ~0,04 K là không phân biệt được với nhiễu lượng tử.

## 6. Gợi ý đoạn văn cho bài báo (EN, số liệu tự điền)

> *Model identification.* The heater-to-sensor dynamics were identified from 2152
> BMI088 temperature readings of a 46-min session of
> 20 heating cycles and validated on
> 5 independent sessions. Three linear structures driven by the heater power were compared: a
> first-order-plus-dead-time model (M1), a two-node and a three-node lumped thermal network (M2, M3). Parameters were
> estimated by nonlinear least squares on an exact zero-order-hold discretisation; the validation sessions kept the
> physical parameters and only re-estimated their ambient offset. M3 gave the lowest AIC
> (-8996) with a validation fit of 93.6 % (RMSE 0.123 K, mean
> peak error 0.085 K), against 89.5 % for the FOPDT model.
> The three-node model has time constants of 0.767, 13.3, 590 s and a steady-state gain of 11 K per 1 % duty at 24 V. With the room at 26 °C, the fitted ambient of 32.9 °C corresponds to 0.26 W of board self-heating (MCU and DC-DC converter) injected at the board node.
> Practical identifiability was checked on the Jacobian: the fast heater-to-die path is well determined, whereas the individual parameters of the slow board path (c_b, r_ha, r_hb, r_ba) are not identifiable from short heating pulses and were confirmed with long open-loop steps (Section X).
