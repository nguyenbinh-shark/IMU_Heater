"""Render the completed offline investigation as a report and scientific figure."""
import hashlib
import json
from pathlib import Path
import sys
import datetime as dt

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t as student

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/hac_diagnosis_20261028"
hw = pd.read_csv(OUT / "hardware_metrics.csv")
rp = pd.read_csv(OUT / "controller_replay_summary.csv")
sp = pd.read_csv(OUT / "simulation_probes.csv")
model = pd.read_csv(OUT / "forced_model_summary.csv")
labels = {"HACpurePI4H": "HAC-delta-u", "FuzzypurePI4H": "FC-delta-u", "PI": "PI", "HACpure": "HAC-u"}
colors = {"HACpurePI4H": "#2369bd", "FuzzypurePI4H": "#e86b32", "PI": "#27805b"}
fig, axes = plt.subplots(2, 2, figsize=(11, 7.5), layout="constrained")
for name, filename in [("HACpurePI4H", "02_HACpurePI4H_r0"),
                       ("FuzzypurePI4H", "03_FuzzypurePI4H_r0"), ("PI", "01_PI_r0_a2")]:
    trace = pd.read_csv(OUT / f"{filename}_controller_replay.csv")
    trace = trace[(trace.t >= 600) & (trace.t <= 700)]
    axes[0,0].step(trace.t, trace.y-40, where="post", label=labels[name], color=colors[name], lw=1.1)
axes[0,0].set(title="Measured holding error: Block 0", xlabel="Run time (s)", ylabel="Measured error (K)")
axes[0,0].legend(fontsize=8)
trace = pd.read_csv(OUT / "02_HACpurePI4H_r0_controller_replay.csv")
trace = trace[(trace.t >= 600) & (trace.t <= 700)]
axes[0,1].step(trace.t, trace.du_error_only, where="post", label="Error alone", color="#27805b")
axes[0,1].step(trace.t, trace.du_rate_contribution, where="post", label="Additional rate contribution", color="#2369bd")
axes[0,1].set(title="HAC command-increment decomposition: same trace", xlabel="Run time (s)", ylabel="Command increment per update")
axes[0,1].legend(fontsize=8)
base = sp[(sp.initial=="hot") & sp.pwm & (sp.rate_scale==1.)]
for name in colors:
    sub = base[base.id==name].groupby("noise_K").sensor_rms_K.mean()
    axes[1,0].plot(sub.index, sub*1000, "o-", color=colors[name], label=labels[name])
axes[1,0].set(title="Synthetic measurement-noise sensitivity (mean of 3 seeds)", xlabel="Added noise before quantization, std (K)", ylabel="Simulated measured RMS error (mK)")
axes[1,0].legend(fontsize=8)
sub = sp[(sp.id=="HACpurePI4H") & (sp.initial=="hot") & sp.pwm & (sp.noise_K==.06)]
g = sub.groupby("rate_scale")[["sensor_rms_K", "Au", "ready_s"]].mean()
for key, lab, color in [("sensor_rms_K", "RMS error", "#2369bd"), ("Au", "Command activity", "#e86b32"),
                        ("ready_s", "Ready time", "#27805b")]:
    axes[1,1].plot(g.index, g[key]/g.loc[1.,key]*100, "o-", label=lab, color=color)
axes[1,1].set(title="Offline rate ablation: synthetic noise std 0.06 K", xlabel="Multiplier on HAC rate input", ylabel="Percent of original controller result")
axes[1,1].legend(fontsize=8)
for ax, letter in zip(axes.flat, "abcd"):
    ax.grid(alpha=.2)
    ax.text(-.12,1.04,f"({letter})",transform=ax.transAxes,fontweight="bold")
fig.savefig(OUT / "diagnosis.png", dpi=180)
fig.savefig(OUT / "diagnosis.svg")
plt.close(fig)

metric_table = []
for name in ["PI", "FuzzypurePI4H", "HACpurePI4H", "HACpure"]:
    s=hw[hw.id==name]
    metric_table.append(f"| {labels[name]} | {s.ss_rms_K.mean()*1000:.1f} | {s.u_tv_per_min.mean():.3f} | {s.ready_s.mean():.1f} | {s.pre.sum()}/{len(s)} |")
replay_max = rp[rp.id=="HACpurePI4H"].board_vs_host_c_max_u.max()
rate = rp.groupby("id")[["du_rate_abs_mean", "du_error_abs_mean"]].mean()
ratio = rate.loc["HACpurePI4H","du_rate_abs_mean"]/rate.loc["HACpurePI4H","du_error_abs_mean"]
orig = g.loc[1.]; half = g.loc[.5]
paired_lines = []
ha = hw[hw.id=="HACpurePI4H"].set_index("block")
for name in ["PI", "FuzzypurePI4H"]:
    other = hw[hw.id==name].set_index("block")
    delta = (ha.ss_rms_K-other.ss_rms_K)*1000
    margin = student.ppf(.975,4)*delta.std(ddof=1)/np.sqrt(5)
    paired_lines.append(f"- HAC trừ {labels[name]}: chênh RMS {delta.mean():.1f} mK; "
                        f"khoảng t 95% [{delta.mean()-margin:.1f}, {delta.mean()+margin:.1f}] mK.")
text = f"""# Điều tra HAC: mô phỏng tốt, phần cứng kém hơn

Lập {dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).isoformat()}. Chỉ phân tích offline;
không điều khiển board, không đổi tham số, firmware, plan hoặc bài báo. E1 đang chạy độc lập.

## Kết luận theo mức bằng chứng

1. **Đã loại trừ được sai tham số và sai triển khai lớn ở bộ điều khiển.** Phát lại
   toàn bộ chuỗi số đọc thực qua đúng mã C biên dịch trên PC và Python. HAC có sai lệch
   lệnh tối đa C-host so với board {replay_max:.3g} trên thang u từ 0 đến 1 (nhỏ hơn
   0,004 count PWM). Đây là kiểm tra trên log thực, không chỉ kiểm tra dữ liệu giả.
   Khác kiến trúc PC/ARM vẫn có sai số float nhỏ; kết quả không chứng minh mọi đường
   firmware đều đúng, nhưng không đủ lớn để giải thích dao động lệnh quan sát được.
2. **Cơ chế có bằng chứng mạnh nhất: cấu hình HAC đang ưu tiên tác động tốc độ quá
   nhiều so với tác động sai số nhỏ quanh setpoint.** Trong 600–900 s, trung bình độ lớn
   phần gia tăng do rate bằng {ratio:.1f} lần phần do error riêng của HAC. FC chỉ khoảng
   {rate.loc['FuzzypurePI4H','du_rate_abs_mean']/rate.loc['FuzzypurePI4H','du_error_abs_mean']:.1f} lần.
   Hai phần được tách bằng F(e,de)-F(e,0), không phải một mô hình cộng tuyến tính toàn cục.
   Tổng hai phần tái tạo delta-u trên board với sai số dưới 1e-5. Đây là độ lớn các phần,
   không phải phần trăm phương sai hay bằng chứng tự nó xác định nguồn nhiễu vật lý.
3. **Đã tái hiện offline sự đảo thứ hạng khi thêm nhiễu đo**, trên cùng mô hình, cùng
   trạng thái nóng ban đầu, cùng PWM nguyên count, cùng chuỗi nhiễu cho từng seed.
   Giảm một nửa rate của HAC ở sigma=0,06 K làm RMS số đọc giảm từ
   {orig.sensor_rms_K*1000:.1f} xuống {half.sensor_rms_K*1000:.1f} mK, hoạt động lệnh giảm từ
   {orig.Au:.3f} xuống {half.Au:.3f}; kết quả nhất quán trên ba seed. Đây là mô phỏng
   nhạy cảm và ablation, chưa phải một bộ điều khiển cải tiến đã kiểm chứng phần cứng.
4. **Chưa xác định duy nhất nguồn dao động trên board.** Có thể gồm biến động nhiệt,
   sai động học/trễ, hoặc nhiễu số đọc; log điều khiển vòng kín hiện tại không tách riêng
   được chúng. Không được gọi sigma=0,06 K là nhiễu cảm biến đã đo. E1 cần thiết để
   kiểm tra lại mô hình bằng kích thích hở vòng độc lập.

## Dữ liệu và chốt kiểm tra

E3a nay có đủ 5 khối / 20 lượt hợp lệ. Kiểm tra status và timestamp trước khi tính
chỉ tiêu; mỗi cặp (controller, block) có đúng một lượt hợp lệ. Loại 01_PI_r0 không có
status ok, 13_HACpurePI4H_r3_a2 có C-gap 2,6 s, và 18_HACpurePI4H_r4 bị ngắt hạn giờ.
Giữ lần 13_HACpurePI4H_r3 đạt tiêu chí và lần 18_HACpurePI4H_r4_a2 chạy lại hợp lệ.
Bốn lượt precondition=false vẫn được giữ đúng kế hoạch; cả năm lượt HAC đều precondition=true.
Các lượt cuối được đo ngày 28/10, còn các lượt trước ngày 23–24/10; không coi đây là cùng
một phiên liên tục không gián đoạn. Không thay số liệu trong paper_v2 tự động.

| Controller | RMS số đọc TB (mK) | A_u TB (phút⁻¹) | Ready TB (s) | Đạt precondition |
|---|---:|---:|---:|---:|
{chr(10).join(metric_table)}

Không dùng yaw_drift_deg trong kết luận: chưa có E4 kiểm soát chuyển động và điều kiện gyro.

Năm khối là năm mẫu ghép cặp; các dòng telemetry không phải mẫu lặp độc lập.
{chr(10).join(paired_lines)}
Các khoảng đều chứa 0. Đây là chẩn đoán cơ chế của cấu hình đang dùng, không phải
tuyên bố khác biệt quần thể đã có ý nghĩa thống kê.

## Vì sao vòng HAC nhạy

Với e=SP-y và de=0, lệch thấp hơn SP 1 LSB (e=+0,125 K) chỉ tạo delta-u=+0,000474,
tương đương khoảng 0,237 count PWM trước khi làm tròn. Lệnh tích lũy qua nhiều lần cập nhật
mới đủ dịch một count, tùy vị trí làm tròn ban đầu. FC tạo khoảng +0,001480 tại cùng điểm,
tức lớn hơn khoảng 3,1 lần.

Nhưng khi e=+0,25 K và de=+0,029296875 K/s, HAC tạo delta-u=+0,011450,
so với +0,000949 khi de=0. Khi tín hiệu lượng tử đi qua nhiều nấc, phản ứng tăng mạnh.
Điều này không có nghĩa HAC luôn có độ nhạy rate lớn hơn FC ở mọi điểm: tại gốc,
độ nhạy rate của HAC còn nhỏ hơn FC; vấn đề là tỷ lệ rate/error và mặt suy luận phi tuyến
trong vùng mà dữ liệu thực đang đi qua.

## Mô phỏng hiện thiếu gì và điều gì không giải thích đủ

- Mô phỏng đang có bước lượng tử nhiệt 0,125 K và trễ nhận dạng 0,293 s; không được nói
  rằng nó bỏ hoàn toàn lượng tử hoặc trễ. Tuy nhiên nó không thêm nhiễu đo ngẫu nhiên.
- Mô phỏng dùng công suất PWM liên tục, trong khi firmware làm tròn duty*10000 thành
  count nguyên. Probe cold-start HAC: thêm PWM nguyên count đổi RMS số đọc từ khoảng
  28,3 thành 35,6 mK, vẫn thấp xa 167,1 mK thực. Đây là sai khác cần sửa cho mô hình,
  nhưng riêng nó chưa giải thích đủ khoảng cách.
- Đổi điều kiện đầu từ cold boot 25 C sang board đã tự nóng làm HAC vẫn tốt trên mô
  hình sạch; vì vậy không thể quy riêng chênh lệch khởi đầu là nguyên nhân chính HAC-delta-u.
  Với HAC-u positional, đổi trạng thái ban đầu làm RMS mô phỏng tăng từ khoảng 60,1 lên
  171,2 mK khi có PWM nguyên count; riêng baseline này nhạy rõ với trạng thái nhiệt/load.
- Chấm trên số đọc mô phỏng thay vì T liên tục không loại bỏ lợi thế HAC trên mô hình
  sạch. Khác định nghĩa chỉ tiêu là một vấn đề so sánh, không đủ giải thích sự đảo thứ hạng.
- Monte Carlo hiện chỉ thay các tham số vật lý trong danh sách của plant.perturb,
  không thay sensor_delay, và không thêm nhiễu đo. Tuning chỉ dùng một seed; hàm cost
  là ITAE nhiệt độ T liên tục + phạt vọt lố, không có thành phần phạt độ nhạy nhiễu
  hoặc hoạt động lệnh. Kết quả phù hợp với cấu hình được tối ưu cho mô hình sạch.

## Phép thử nhiễu có kiểm soát (không phải kết quả đo cảm biến)

Board mô hình đã nóng cân bằng ở phòng 26 C, nguồn 24 V, delay nhận dạng, PWM nguyên
count. Nhiễu Gaussian độc lập được thêm trước lượng tử, ba seed 0,1,2 dùng chung cho
các controller. Không tune lại tham số. Ở sigma=0,06 K:

| Controller | RMS số đọc mô phỏng (mK) | A_u |
|---|---:|---:|
| PI | 75,7 | 0,267 |
| FC-delta-u | 115,1 | 0,281 |
| HAC-delta-u | 135,1 | 0,375 |

Thứ hạng giống thực nghiệm; mức nhiễu là giả định để kiểm tra cơ chế, chưa suy ra
được từ log. Không coi đây là validation độc lập hoặc bằng chứng HA nói chung kém.

## Kiểm tra mô hình bằng đầu vào đo thực

Phát lại duty và điện áp G thực qua động học M3 cố định. Để không quy sai lệch khởi đầu
cho động học, fit lại trạng thái nhiệt ban đầu và ambient hằng trên toàn bộ mỗi trace.
RMSE phần dư 600–900 s TB của các lượt HAC vẫn khoảng
{model[model.id=='HACpurePI4H'].residual_rmse_steady_K.mean()*1000:.1f} mK. Đây là fit chẩn đoán
trên cùng dữ liệu, không phải validation, và phần dư không đồng nghĩa nhiễu đo thuần túy.

Thử thêm fit gain/trễ trên log vòng kín cũng không phân biệt được duy nhất các nguồn;
nhiều nghiệm gain chạm biên tìm kiếm 0,5. Không được dùng các nghiệm đó làm gain vật lý
mới hoặc tune lại controller. Chờ E1 hở vòng để kiểm tra.

## Bước tiếp theo

1. Giữ nguyên phiên E1 và tham số hiện tại; dùng bước hở vòng kiểm chứng mô hình,
   fit trên các bước được định trước và giữ staircase để validation.
2. Bổ sung PWM nguyên count, khởi tạo board đã nóng, cùng định nghĩa chỉ tiêu và
   các mức nhiễu/độ trễ có căn cứ vào mô hình thử offline; giữ riêng phiên bản mô hình.
3. Sau đó mới đề xuất phiên bản HAC giảm/giới hạn nhánh tốc độ hoặc xử lý lượng tử.
   So với HAC gốc, FC và PI bằng một chiến dịch phần cứng riêng. Không sửa E3a hồi tố.

![Offline diagnosis](diagnosis.png)

## Tái lập

```powershell
rtk proxy python -X utf8 bench/diagnose_hac.py --out data/<new_diagnosis_folder>
rtk proxy python -X utf8 bench/hac_model_probes.py --out data/<new_diagnosis_folder> --forced
```

hardware_metrics.csv: 20 lượt đã qua gate; controller_replay_summary.csv: sai lệch bản
C/Python/log; local_surface.csv: các điểm e/de; simulation_probes.csv: từng seed và ablation;
forced_model_summary.csv: fit chẩn đoán; manifest.json: chọn/loại và hash các log gốc.
"""
(OUT / "report.md").write_text(text,encoding="utf-8")
manifest=json.loads((OUT/"manifest.json").read_text())
for rel in ["bench/diagnose_hac.py","bench/hac_model_probes.py","sim/controllers.py","sim/plant.py",
            "sim/sim.py","firmware/App/controllers.c","firmware/App/rig.c","firmware/App/hw.c",
            "sim/results/pure_pi4h_fc/tuned_params.json", "data/identified/20261022_231653/identified_params.json"]:
    manifest["sha256"][rel]=hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()
(OUT/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
print(OUT/"report.md")
