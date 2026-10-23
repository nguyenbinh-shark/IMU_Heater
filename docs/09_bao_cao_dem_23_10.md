# 9. Báo cáo làm việc đêm 22–23/10/2026

Viết cho người dùng đọc lúc 6h sáng. Mọi số trong đây là mô phỏng trên mô hình nhận dạng sơ bộ
(`data/identified/20261022_231653`), trừ khi ghi khác.

## 1. Tóm tắt

- **Phần cứng: chưa chạy được.** Từ khoảng 1h, ST-Link vẫn nhận (đọc được 3,18 V) nhưng MCU
  không trả lời SWD (`STLINK_JTAG_GET_IDCODE_ERROR`, cả STM32CubeProgrammer lẫn OpenOCD, ở
  100 kHz–1 MHz, có và không reset). Nhiều khả năng board đã mất nguồn hoặc lỏng dây SWD.
  Firmware 0.2.1 **chưa nạp**, E3 **chưa chạy**. Một vòng thử kết nối lại mỗi 5 phút chạy suốt
  đêm (xem mục 6).
- **Đã chuẩn bị để chạy E3 không cần USB-UART**: `run_plan.py --stlink` (mục 5).
- **Mô phỏng chỉ so sánh bộ điều khiển (không boost), có thêm trễ đo 0,29 s**: xong tune
  (3050 lần đánh giá mỗi bộ), đánh giá, Monte Carlo, hình.
- **Kết quả với hàm chi phí gốc**: HAC+FF chi phí thấp nhất (0,234; FC+FF 0,244; PI+FF 0,428),
  nhưng **phần lớn khoảng chênh đến từ cách định nghĩa vọt lố**: FC/HAC đứng ngay dưới 40 °C để
  né phạt một độ lệch nhỏ hơn một bước đo, cảm biến không thấy (mục 3.2). Trên board, bộ tham
  số này sẽ làm FC/HAC trông tệ hơn PI (mục 3.5).
- **Với biến thể chỉ phạt phần cảm biến thấy được** (để riêng, chưa ghi đè): HAC/FC giữ nhiệt
  tốt hơn PI thật sự: RMS 0,035 so với 0,052 K, PWM êm hơn 4–8 lần, bền qua 2 seed của bộ tối
  ưu. Đổi lại, chúng sẵn sàng chậm gấp đôi (48–66 s so với 26 s). Yaw trôi sau calib thì không
  bền theo seed, không nên nhận (mục 3.3).
- **Lập luận cho bài** (mục 3.4): PI một bộ gain không làm được cả hai việc. Gain đủ cao để giữ
  nhiệt tốt như HAC thì vọt lố 3 K lúc khởi động. HAC xử lý được cả sai số lớn lẫn sai số nhỏ
  bằng một bộ điều khiển. Khi có boost lo phần khởi động, PI lại ngang hoặc hơn.
- **Pareto** (mục 4, đủ ngân sách): cần sẵn sàng dưới 30 s thì chỉ PI làm được. Chấp nhận
  khoảng 35–40 s thì FC/HAC giữ nhiệt tốt hơn PI (RMS thấp hơn 1/3, PWM êm hơn 6 lần); HAC ở
  40 s còn chống nhiễu tốt nhất. Đây có thể là hình chính của bài.
- **Cần bạn quyết** (mục 7): hàm chi phí chính thức và bộ tham số cho E3.

## 2. Mô phỏng không boost

Thay đổi so với lượt trước:
- Bỏ boost khỏi so sánh: mọi bộ khởi động từ u = 0, như E3 trên board.
- Thêm trễ đo 0,29 s đã nhận dạng (`PlantParams.sensor_delay`, lấy từ `delay_s`). Trễ này
  quan trọng: bộ HAC tune lượt trước (có boost) chạy không boost thì dao động 0,30 K RMS khi
  có trễ, so với 0,04 K khi không.

Tune: `sim/results/tune_log.txt`, Monte Carlo 30 mô hình ±20 %: `sim/results/summary.md`.

| Cấu hình | Chi phí tune | Vào dải ±0,5 K (trung vị) | Sẵn sàng calib (trung vị) | RMS xác lập | Sai lệch khi nhiễu p95 | Độ giật u |
|---|---|---|---|---|---|---|
| Vendor | — | 49 % số lần, 600 s | 14 % số lần | 0,72 K | 2,16 K | 8,9 |
| PI+FF | 0,428 | 9,9 s | 25,6 s | 0,052 K | 1,29 K | 0,147 |
| FC+FF | 0,244 | 37,4 s | 56,3 s | 0,064 K | 1,67 K | 0,071 |
| HAC+FF | 0,234 | 43,8 s | 62,1 s | 0,070 K | 1,84 K | 0,135 |

Đọc bảng: PI nhanh hơn, RMS xác lập thấp hơn và chống nhiễu tốt hơn; FC êm nhất (độ giật u
bằng một nửa). HAC không hơn PI ở chỉ tiêu nào ngoài chi phí tune.

## 3. Các phát hiện về cách so sánh

### 3.1. FC/HAC dạng gia số khởi động chậm vì cấu trúc

FC và HAC là PI dạng gia số: u += Ku·f(sat(Ke·e), sat(Kd·ė)). Khi sai số lớn, đầu vào bị bão
hòa nên mỗi lần lấy mẫu u chỉ tăng được một lượng giới hạn, và đạo hàm âm khi nhiệt độ lên
nhanh còn kéo f về 0. Trên hình `sim/results/figures/cold_start_25.png`, công suất HAC/FC
chỉ lên khoảng 0,25 W, không bao giờ chạm mức trần 0,61 W như PI. Vì vậy lập luận "trần 5 %
làm mọi bộ bão hòa giống boost" chỉ đúng với PI dạng vị trí. Đây là đặc điểm của cấu trúc PI mờ
gia số, không phải của logic mờ hay đại số gia tử, và cần nêu trong bài.

### 3.2. Phần thắng chi phí của FC/HAC nằm dưới một bước đo

Hàm chi phí tune = ITAE chuẩn hóa + vọt lố, trong đó vọt lố = max(T − 40) trên nhiệt độ thật
**trong toàn bộ thời gian trước nhiễu, kể cả lúc xác lập**. Do cảm biến lượng tử 0,125 K, mọi bộ
có tích phân đều đứng yên ở bất kỳ đâu trong ô [39,9375; 40,0625) mà cảm biến đọc là 40,000.
- PI (2 tham số) dừng ở khoảng +0,05 K: cảm biến đọc đúng 40,000 trong 87 % thời gian, nhưng
  hàm chi phí tính 0,087 K "vọt lố" mỗi kịch bản, tổng 0,26 trên chi phí 0,43.
- FC/HAC (7 tham số) tìm được cách đứng ngay dưới 40 (−0,06 đến −0,08 K): cảm biến đọc 39,875
  trong 54–66 % thời gian, "vọt lố" bằng 0.

Như vậy phần lớn khoảng cách chi phí 0,43 so với 0,24 là thứ cảm biến không phân biệt được,
và trên board (chỉ có số đo lượng tử) cũng không đo được. Bộ tối ưu khai thác định nghĩa hàm chi
phí, không phải bộ điều khiển tốt hơn.

Để kiểm tra, đã chạy một **biến thể** chỉ phạt phần vượt 40 + nửa bước đo (0,0625 K), tức phần
cảm biến thấy được (`tune.py --os-deadband 0.0625`). Kết quả lưu riêng ở
`sim/results/os_deadband/`, **không** ghi đè bộ tham số chính.

### 3.3. Kết quả với biến thể chi phí

Cùng bộ tối ưu, cùng 3050 lần đánh giá mỗi bộ. Monte Carlo 30 mô hình ±20 %
(`sim/results/os_deadband/summary.md`); yaw trôi tính trên 207/210 lần chạy mà cả 6 bộ thiết kế
đều có số (bảng tự động của `evaluate.py` lấy tập chung có cả Vendor, chỉ còn 15 lần, quá ít).

| Cấu hình | Chi phí tune | Sẵn sàng calib (trung vị) | Lệch TB xác lập | RMS xác lập | Sai lệch khi nhiễu p95 | Yaw trôi TB / p95 | Độ giật u |
|---|---|---|---|---|---|---|---|
| PI+FF | 0,239 | 25,9 s | +0,051 K | 0,052 K | 1,29 K | 0,90° / 1,80° | 0,145 |
| FC+FF | 0,151 | 47,7 s | +0,005 K | 0,035 K | 1,56 K | 0,70° / 1,38° | 0,023 |
| HAC+FF | 0,144 | 55,0 s | +0,001 K | 0,035 K | 1,33 K | 0,68° / 1,25° | 0,036 |

(Lệch trung bình lấy ở kịch bản cold_start_25, danh nghĩa.)

Khi không còn được "ăn điểm" dưới một bước đo, FC/HAC đứng đúng giữa điểm đặt và cho thấy ưu
thế thật ở **pha giữ nhiệt**: RMS xác lập thấp hơn PI khoảng 33 %, PWM êm hơn 4–6 lần (yaw
trôi sau khi khóa bias ít hơn khoảng 25–30 % ở seed 1, nhưng không lặp lại ở seed 2, xem dưới).
Đổi lại, chúng **sẵn sàng chậm gấp đôi** (48–55 s so với 26 s, mục 3.1). Chống nhiễu: HAC+FF gần bằng PI (1,33 so với 1,29 K), FC kém hơn (1,56 K).
HAC và FC gần như ngang nhau; HAC nhỉnh hơn ở chống nhiễu, FC nhỉnh hơn ở độ êm.

**Kiểm tra theo seed của bộ tối ưu** (seed 2, `sim/results/os_deadband_seed2/`), cấu hình +FF:

| Chỉ tiêu (Monte Carlo) | Seed 1: PI / FC / HAC | Seed 2: PI / FC / HAC |
|---|---|---|
| Chi phí tune | 0,239 / 0,151 / 0,144 | 0,239 / 0,144 / 0,144 |
| Sẵn sàng (trung vị) | 26 / 48 / 55 s | 26 / 66 / 61 s |
| RMS xác lập | 0,052 / 0,035 / 0,035 K | 0,052 / 0,036 / 0,035 K |
| Sai lệch khi nhiễu p95 | 1,29 / 1,56 / 1,33 K | 1,27 / 1,31 / 1,29 K |
| Độ giật u | 0,145 / 0,023 / 0,036 | 0,145 / 0,042 / 0,035 |
| Yaw trôi TB | 0,90 / 0,70 / 0,68° | 0,86 / 0,94 / 0,94° |

Bền theo seed: chi phí, RMS xác lập, độ êm, thời gian sẵn sàng chậm hơn. **Không bền**: yaw trôi
(seed 2 thì HAC+FF không còn hơn PI+FF) và thứ tự FC/HAC. Chỉ nên nhận ưu thế ở RMS và độ êm.

Mặt điều khiển của bộ biến thể: `sim/results/os_deadband/paper/fig_ctrl_surfaces.png`. HAC học
được mặt bất đối xứng: phía tăng sấy bão hòa ở +0,6, phía giảm sấy tới −0,97, tức "phanh" mạnh
hơn "ga". Đây là kiểu diễn giải ngôn ngữ đưa được vào bài.

PI dừng ở +0,05 K vì board nóng dần (mode chậm): khi cảm biến đọc đúng 40,000 thì sai số
bằng 0, tích phân đứng yên, nhiệt độ thật trôi lên tới mép trên của ô rồi mới bị kéo lại. FC/HAC
có thêm thành phần tốc độ đổi nhiệt nên giữ được ở giữa ô.

Đây là kết quả hợp lý để viết bài theo hướng: **HAC/FC giữ nhiệt tốt hơn và êm hơn PI với cảm
biến thô, đổi lại khởi động chậm hơn**; bài toán robot cần cả hai (mục 7).

### 3.4. Vì sao PI không giữ nhiệt tốt bằng: một bộ gain cho hai việc

PI có 2 tham số tuyến tính, phải dùng chung cho khởi động (sai số 15 K) và giữ nhiệt (sai số
dưới 0,125 K). Kiểm tra bằng bộ PI+FF tune **có** boost (Kp 0,16 /K, Ti 6,4 s), đem chạy
**không** boost:

| PI+FF | Vọt lố | RMS xác lập | Sai lệch khi gió | Chi phí (biến thể) |
|---|---|---|---|---|
| Gain cao (tune có boost), chạy không boost | **2,98 K** | 0,029–0,032 K | 0,86 K | 8,84 |
| Gain thấp (tune không boost) | 0,086 K | 0,051–0,052 K | 1,11 K | 0,24 |

Gain cao giữ nhiệt rất tốt nhưng vọt lố 3 K khi khởi động; tối ưu không boost buộc phải hạ gain,
và PI giữ nhiệt kém đi. FC/HAC nhờ mặt điều khiển phi tuyến tách được một phần hai việc: giữ
nhiệt 0,035 K mà không vọt lố, đổi lại khởi động chậm (mục 3.1). Đây là lập luận cốt lõi cho
bài: **ưu thế của HAC là xử lý được cả sai số lớn lúc khởi động lẫn sai số nhỏ lúc giữ nhiệt
bằng một bộ điều khiển, điều mà một bộ gain PI tuyến tính không làm được.**

Có boost, phần khởi động do boost làm, PI dùng được gain cao, và PI lại ngang hoặc hơn. Kết
quả tune có boost với chi phí biến thể (`sim/results/os_deadband_boost/summary.md`, Monte Carlo):
PI+FF RMS 0,032 K, sai lệch khi nhiễu p95 1,00 K, sẵn sàng 36 s; HAC+FF RMS 0,035 K, 1,44 K,
52 s, chỉ êm hơn (độ giật u 0,036 so với 0,068). Chi phí của mọi bộ (~1,15) vẫn bị vọt lố của
chính boost (~0,36 K mỗi kịch bản, vượt dải không phạt) lấn át. Như vậy, trong ứng dụng có boost,
PI + boost là đối thủ mạnh; bài nên nói rõ điều này.

### 3.5. Trên board có thấy được không

Board chỉ cho số đo lượng tử (0,125 K) và u trong dòng `C`. Mô phỏng cold_start_25 có bù áp,
8 pha lấy mẫu, 300 s cuối, tính trên đúng những gì board ghi được:

| Bộ tham số | Cấu hình | Số đo khác 40,000 | RMS số đo | Sẵn sàng | Độ giật u |
|---|---|---|---|---|---|
| Gốc | PI+FF | 13 % | 0,044 K | 25 s | 0,132 |
| Gốc | FC+FF | 66 % | 0,101 K | 55 s | 0,099 |
| Gốc | HAC+FF | 54 % | 0,092 K | 69 s | 0,134 |
| Biến thể | PI+FF | 12 % | 0,044 K | 25 s | 0,128 |
| Biến thể | FC+FF | 5 % | 0,028 K | 46 s | 0,017 |
| Biến thể | HAC+FF | 2 % | 0,020 K | 52 s | 0,016 |

Với bộ gốc, trên board FC/HAC sẽ trông **tệ hơn** PI (phần lớn thời gian đọc 39,875), đúng
ngược với bảng chi phí. Với bộ biến thể, HAC đọc đúng 40,000 trong 98 % thời gian và u giật ít
hơn PI 8 lần: khác biệt đủ lớn để E3 đo được.

### 3.6. Nới biên tham số (sáng 23/10)

Ở mọi lượt tune trên, gần như mọi bộ FC/HAC đều chạm **biên dưới log Kd = 0 (Kd ≥ 1 s/K)**, vài
bộ chạm thêm log Ke ≥ −1 và γ ≥ 0,4. Đã nới biên cho cả ba bộ (bảng biên mới ghi trong
`meta.bounds` của `tuned_params.json`, mã ở `sim/controllers.py`): log Ke −2…1,5; log Kd −2…3;
log Ku −3…0; θ 0,05…0,95; α 0,02…0,98; γ 0,25…3; PI log Kp −3…1, log Ti 0…3,5. Tune lại, cùng
3050 lần đánh giá: `sim/results/wide_os_deadband/` (chi phí biến thể), `sim/results/wide/` (chi
phí gốc).

Biến thể chi phí, Monte Carlo, cấu hình +FF:

| | Chi phí tune | Kd | Sẵn sàng (trung vị) | RMS xác lập | Sai lệch khi nhiễu p95 | Độ giật u |
|---|---|---|---|---|---|---|
| PI+FF (biên cũ → mới) | 0,239 → 0,240 | — | 26 → 26 s | 0,052 → 0,052 K | 1,29 → 1,28 K | 0,145 → 0,145 |
| FC+FF | 0,151 → 0,141 | 1,03 → 0,18 s/K | 48 → 62 s | 0,035 → 0,035 K | 1,56 → 1,28 K | 0,023 → 0,034 |
| HAC+FF | 0,144 → **0,139** | 1,20 → 0,38 s/K | 55 → **46 s** | 0,035 → 0,035 K | 1,33 → 1,43 K | 0,036 → **0,027** |

- Các cấu hình +FF không còn chạm biên nào. Kd tối ưu 0,18–0,41 s/K, dưới mức chặn cũ: biên cũ
  đúng là đã chặn FC/HAC.
- Lợi ích nhỏ: chi phí giảm 3–7 %. HAC+FF sẵn sàng sớm hơn 9 s (Ku lớn gấp đôi, u tăng tối đa
  0,125 mỗi lần cập nhật thay vì 0,070, nên từ 0 lên hết công suất tối thiểu 10 s thay vì 18 s).
  FC+FF chống nhiễu tốt lên (1,28 K, ngang PI) nhưng sẵn sàng chậm đi.
- HAC không FF tệ đi ở Monte Carlo (sẵn sàng 87 s, RMS 0,047 K) và chạm biên mới log Ku = 0:
  với khoảng tìm kiếm rộng hơn mà cùng ngân sách, bộ tối ưu hội tụ kém hơn ở cấu hình này.
- Kết luận chính không đổi: FC/HAC giữ nhiệt tốt hơn và êm hơn PI, đổi lại sẵn sàng chậm hơn.

Hình của bộ biên mới: `sim/results/wide_os_deadband/paper/`.

## 4. Phân tích Pareto: thời gian sẵn sàng so với chi phí

Một điểm tune cho mỗi bộ không nói gì về khởi động, vì ITAE gần như không phạt pha khởi động
(sai số đầu được nhân với t nhỏ). `sim/pareto.py` tune lại mỗi bộ với ràng buộc thời gian sẵn
sàng calib ≤ R, cùng bộ tối ưu, quần thể 50, cấu hình +FF như E3.

**Lượt đầu, chi phí gốc, 31 thế hệ (1550 lần đánh giá mỗi điểm)**, R = 15–90 s
(`sim/results/pareto_ff.json`, hình `sim/results/paper/fig_pareto_ff.png`):

| Giới hạn R | PI+FF: chi phí / sẵn sàng | FC+FF | HAC+FF |
|---|---|---|---|
| 15–20 s | 0,428 / 20,5 s (chưa đạt 15 s) | không đạt (≥ 31 s) | không đạt (≥ 33 s) |
| 30 s | 0,427 / 23,0 s | 0,595 / 29,4 s | không đạt (30,7 s, chi phí 1,72) |
| 45 s | 0,428 / 20,5 s | 0,335 / 38,4 s | 0,504 / 38,4 s |
| 60 s | 0,428 / 23,0 s | 0,243 / 52,5 s | 0,278 / 52,5 s |
| 90 s | 0,431 / 21,8 s | 0,233 / 51,2 s | 0,240 / 66,6 s |

- FC/HAC không xuống dưới khoảng 30 s; PI ~21 s ở mọi R.
- FC/HAC chỉ rẻ hơn PI khi cho phép sẵn sàng sau ≥ 38 s (FC) hoặc ≥ 50 s (HAC), và phần rẻ
  hơn đó vẫn lẫn hiệu ứng mục 3.2.
- Điểm HAC ở R = 30 s tệ hơn ở R = 15 s: bộ tối ưu chưa hội tụ với hàm phạt (1550 lần đánh
  giá). Các điểm có ràng buộc của FC/HAC vì vậy chỉ mang tính chỉ hướng.

Một lượt cùng ngân sách 1550 với chi phí biến thể cũng cho các điểm không đơn điệu; lượt đủ ngân
sách dưới đây thay thế nó (lượt 1550 vẫn để ở `sim/results/os_deadband/pareto_ff.json`).

**Chạy lại đủ ngân sách** (3050 lần đánh giá mỗi điểm như tune chính, chi phí biến thể, R = 25–60 s;
`sim/results/os_deadband/pareto_full/`, hình `.../paper/fig_pareto_ff.png`). Kết quả đơn điệu:

| Giới hạn R | PI+FF: chi phí / sẵn sàng / RMS / nhiễu / giật u | FC+FF | HAC+FF |
|---|---|---|---|
| 25 s | 0,238 / 23 s / 52 mK / 1,13 K / 0,157 | không đạt | không đạt |
| 30 s | 0,238 / 23 s / 52 mK / 1,13 K / 0,151 | 0,319 / 29 s / 55 mK / 1,57 K / 0,113 | không đạt (31 s) |
| 35 s | 0,240 / 21 s / 53 mK / 1,12 K / 0,155 | **0,150** / 35 s / 35 mK / 1,50 K / 0,021 | 0,212 / 33 s / 46 mK / 1,21 K / 0,031 |
| 40 s | 0,239 / 21 s / 52 mK / 1,12 K / 0,158 | 0,147 / 37 s / 33 mK / 1,38 K / 0,023 | **0,153** / 38 s / 34 mK / **1,09 K** / 0,027 |
| 50 s | 0,239 / 31 s / 52 mK / 1,10 K / 0,154 | 0,138 / 50 s / 36 mK / 1,40 K / 0,037 | 0,142 / 50 s / 39 mK / 1,08 K / 0,049 |
| 60 s | 0,240 / 23 s / 52 mK / 1,14 K / 0,157 | 0,143 / 56 s / 34 mK / 1,16 K / 0,050 | 0,144 / 51 s / 36 mK / 1,18 K / 0,038 |

(Nhiễu = sai lệch lớn nhất khi có nhiễu, lấy kịch bản xấu nhất trong TRAIN.)

Đường FC/HAC có **điểm gãy ở khoảng 35–38 s**: chấp nhận sẵn sàng chậm hơn PI khoảng 15 s là
được RMS xác lập thấp hơn khoảng 1/3 và PWM êm hơn khoảng 6 lần; HAC ở R = 40 s còn chống nhiễu
tốt nhất (1,09 so với 1,12 K của PI). Ràng buộc 40 s gần như không tốn gì so với bản không ràng
buộc (chi phí 0,153 so với 0,144), mà sẵn sàng sớm hơn khoảng 15 s. Nếu muốn một bộ tham số cho
ứng dụng, bộ HAC+FF ở R = 40 s là ứng viên tốt (tham số trong `pareto_ff.json`, điểm
`"controller": "HAC", "limit_s": 40`). Dưới 30 s chỉ PI làm được.

Kiểm tra lại điểm gãy với seed 2 (R = 35 và 40 s, `sim/results/os_deadband/pareto_full_seed2/`):

| Giới hạn R | PI+FF | FC+FF | HAC+FF |
|---|---|---|---|
| 35 s | 0,239 / 21 s / 52 mK / 1,13 K / 0,157 | 0,223 / 35 s / 39 mK / 1,54 K / 0,070 | **0,158** / 35 s / 34 mK / 1,09 K / 0,022 |
| 40 s | 0,239 / 23 s / 52 mK / 1,13 K / 0,154 | 0,151 / 35 s / 39 mK / 1,30 K / 0,041 | 0,152 / 40 s / 34 mK / 1,18 K / 0,026 |

Điểm gãy ở 35–40 s và ưu thế giữ nhiệt của FC/HAC so với PI lặp lại. Thứ tự FC/HAC thì đổi theo
seed (seed 1: FC hơn ở 35 s; seed 2: HAC hơn), nên không nên nhận HAC hơn FC về chất lượng; khác
biệt HAC/FC nên dựa vào thời gian tính trên MCU và khả năng diễn giải.

Hình này (sau khi chỉnh trình bày) có thể là hình chính của bài: so sánh không phụ thuộc trọng số.

## 5. Chạy E3 qua ST-Link (không cần USB-UART)

Máy không có USB-UART, chỉ có ST-Link V2. Firmware ghi mọi dòng UART vào vòng đệm TX 4096 byte
trong RAM (`tx_buf`, `tx_head` trong `firmware/App/link.c`). `bench/stlink_transport.py` đọc
vòng đệm đó qua SWD mỗi 0,1 s và ghi lệnh vào hàng đợi lệnh RX, nên `rig.Rig` và `run_plan.py`
nhận đúng các dòng G/C/I/E, kể cả ack, như qua cổng COM. Test: `tests/test_stlink_transport.py`
(dựng lại dòng qua vòng đệm có quay vòng; chạy Rig trên rig giả qua vòng đệm mô phỏng). Hướng
dẫn: `docs/03`, mục Chạy.

Khi board có nguồn và SWD kết nối được:

```powershell
# 1. Nạp firmware 0.2.1 (đã build, có θ bất đối xứng)
& 'C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe' `
    -c port=SWD -w P:\Prj_STM32\IMU_Heater\firmware\build\imu_heater_rig.hex -v -rst
# 2. E3a, 1 khối thử trước (4 lần chạy, khoảng 2–3 h tùy thời gian nguội)
cd P:\Prj_STM32\IMU_Heater\bench
python run_plan.py plans/E3a_compare_24V.json --stlink --room 26 --yes --repeats 1
```

Nếu chưa quyết bộ tham số (mục 7), `plans/E3a_both_cost_variants_24V.json` chạy cả hai trong
một phiên: Vendor, PI+FF, FC+FF và HAC+FF của bộ gốc, cộng FC+FF_db và HAC+FF_db của bộ biến thể
(tham số ghi thẳng trong file), 1 khối, khoảng 4 h. Đã chạy thử trọn trên rig giả và
`analyze_runs.py` đọc được.

```powershell
python run_plan.py plans/E3a_both_cost_variants_24V.json --stlink --room 26 --yes
```

Chưa kiểm tra trên board thật: tốc độ đọc vòng đệm qua OpenOCD. Sau lần chạy đầu cần xem dòng
"SWD: longest poll gap" (phải dưới khoảng 1 s) và `t_ms` liên tục trong `G.csv`.

## 6. Việc phần cứng trong đêm

- Khoảng 1h: ST-Link nhận, MCU không trả lời. Thử STM32CubeProgrammer (normal, under-reset,
  hotplug, 100 kHz–1 MHz) và OpenOCD (100–1000 kHz, có reset): đều lỗi IDCODE.
- Vòng thử lại mỗi 5 phút chạy nền suốt đêm; nếu kết nối được thì mình nạp 0.2.1 và chạy E3a.
  Đến 5h20 vẫn chưa lần nào kết nối được, nên không có dữ liệu phần cứng mới.
- Nguyên nhân (người dùng xác nhận sáng 23/10): **dây ST-Link bị đứt**, phải mua dây mới. Bộ tự
  chạy (thử SWD rồi nạp và chạy E3a) đã dừng; khi có dây mới thì chạy tay theo mục 5.
- Không ghi được gì vào board trong đêm: firmware trên board vẫn là bản nạp hôm 22/10 (0.2.0).

## 7. Đề xuất cho buổi sáng

Cần người dùng quyết định:
1. **Hàm chi phí nào là chính thức** cho bài: bản gốc (FC/HAC thắng nhờ hiệu ứng dưới một bước
   đo) hay biến thể chỉ phạt phần cảm biến thấy được. Theo mình, biến thể hợp lý hơn và dễ bảo
   vệ trước phản biện; nhưng đổi hàm chi phí sau khi đã thấy kết quả cũng phải được nêu rõ trong
   bài, kèm kết quả của cả hai.
2. **Cách trình bày so sánh**: đề xuất dùng mặt Pareto (thời gian sẵn sàng so với độ ổn định),
   không phụ thuộc trọng số, thay vì một con số chi phí.
3. **Bộ tham số cho E3**: theo mình nên dùng bộ biến thể (mục 3.5: bộ gốc sẽ làm FC/HAC trông
   tệ hơn trên board vì một hiệu ứng mà cảm biến không đo được). Muốn dùng thì chép
   `sim/results/os_deadband/tuned_params.json` đè lên `sim/results/tuned_params.json` (file
   `run_plan.py` đọc), hoặc chạy lại `tune.py` với `--os-deadband 0.0625` không kèm `--results`.
   Mình chưa đè, để bạn quyết. Một lựa chọn khác cho ứng dụng: bộ HAC+FF tune với ràng buộc
   sẵn sàng ≤ 40 s (mục 4), giữ nhiệt gần như bản không ràng buộc mà sẵn sàng sớm hơn ~15 s.
4. **Số lần lặp E3**: kế hoạch đang là 3 khối, nhưng Mann–Whitney 3 so với 3 có p nhỏ nhất 0,10,
   không bao giờ dưới 0,05. Cần ít nhất 4, nên chạy 5 cho các cấu hình chính (đã ghi vào
   docs/03). Hiệu ứng trong mô phỏng rất lớn (d > 5 ở độ giật u, RMS xác lập, thời gian sẵn
   sàng), nên 5 lần là đủ nếu board không ồn hơn mô phỏng nhiều. Mỗi lần khoảng 40 phút kể cả
   nguội: E3a 4 cấu hình × 5 khối mất khoảng 13 h.

Kiểm tra phần cứng: nguồn 24 V của board, dây SWD (SWDIO, SWCLK, GND), rồi chạy lệnh mục 5.
