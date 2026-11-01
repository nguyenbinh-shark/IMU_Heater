# 11. Bàn giao công việc dở dang (23/10/2026, 17:40)

> Cập nhật 24/10, 09:12: người dùng xác nhận phòng 26 °C và cho phép chạy đến **20:00
> ngày 24/10/2026 (UTC+7)**. Kiểm tra không còn runner/OpenOCD cũ trước khi tiếp tục;
> metadata ghi 10/20 lượt E3a `ok`, chỉ số tiếp theo là 10 (lượt 11). Smoke trực tiếp
> xác nhận flash khớp ELF, IMU 31,5 °C, MCU khoảng 32 °C, VCC_IN 23,90 V, không lỗi,
> IDLE/PWM 0. Chương trình nền `bench/day_run.py` PID 15520 tiếp tục E3a → E3c → E1;
> trạng thái tại `data/day_20261024_091208/state.json`, log điều phối tại
> `data/day_20261024_091208.log`, log từng phép đo giữ đường dẫn bên dưới.
> Mọi runner nhận `--stop-at 2026-10-24T20:00:00+07:00`: dừng cả khi đang chờ nhiệt
> hoặc đang đo, lưu lần bị ngắt là `interrupted (scheduled deadline)`, gửi IDLE/FAN 0
> và kiểm tra telemetry mới xác nhận PWM 0. Kết quả tắt được ghi vào log `FINAL_OFF`
> và `shutdown_<time>.json` trong phiên. Đã thử deadline trên rig giả ở cả hai pha
> và chạy lại kiểm tra fake-rig/ST-Link; chưa xác nhận mốc dừng thực tế lúc 20:00.
> Plan, tham số đóng băng và ELF đều khớp SHA256 phiên cũ; không chỉnh controller.
> Chưa phân tích chỉ tiêu nhiệt E3a. Observer hậu xử lý cũ không còn chạy; chưa
> khởi động lại observer. Cần kiểm tra tiến trình và trạng thái trực tiếp khi tiếp nhận,
> không lấy các PID hay số lượt trong ghi chú làm trạng thái hiện tại.

> Cập nhật 24/10, 15:14: runner phiên sáng đã tự dừng lúc 14:56 sau lỗi SWD; lần tắt
> cuối không nhận được xác nhận mới. ST-Link vẫn hiện diện ở USB (PnP Status OK), nhưng
> OpenOCD đã không kết nối được target. Phép thử `bench/stlink_smoke.py --seconds 2`
> lúc 15:13 xác minh flash khớp ELF và đọc telemetry mới: IMU 32,25–32,375 °C,
> VCC_IN khoảng 23,63 V, không lỗi, IDLE/PWM 0; hoàn tất với `FINAL_OFF` ở IDLE/PWM 0.
> Đã nối lại E3a từ index 13 trong attempt mới nếu thư mục index cũ tồn tại, không ghi
> đè dữ liệu lần lỗi. Điều phối PID 25072, runner PID 980 tại thời điểm ghi; trạng thái
> `data/day_20261024_151358/state.json`, log `data/day_20261024_151358.log` và
> `data/E3a_4fam_noFF_24V_console.log`. Hạn dừng vẫn 20:00 UTC+7. Kiểm tra lại PID,
> state và telemetry khi bàn giao; PID ở đây chỉ là ảnh chụp lúc 15:14.

> Cập nhật 21:30: vẫn chạy trên máy cũ. Người dùng chủ động ngắt điện 17:14–21:00. E3a chạy tiếp
> từ lần 5 lúc 21:14; khi xong, `bench/overnight_24_10.sh` tự chạy E3c rồi E1,
> log ở `data/E3c_HACdu_console.log` và `data/E1_step_console.log`.

> Cập nhật 24/10, 00:50: E3a vẫn chạy trên máy hiện tại (`python` PID 13584, OpenOCD PID 15584),
> 7/20 lần `ok`; lần 8 đang chờ nguội. Script qua đêm còn sống, sẽ tiếp tục E3c → E1. Không chạy
> resume song song. Hậu xử lý độc lập: `paper/generated/complete_e3a.py ... --watch-pid 13584`,
> trạng thái/log ở `data/e3a_postprocess/`; chỉ tính kết quả và cập nhật bản thảo sau khi đủ đúng
> 5 khối và tiến trình E3a đã kết thúc. Kiểm tra lại tiến trình và `state.json` khi tiếp nhận;
> dòng này không xác nhận E3a, E3c, E1 hoặc PDF đã hoàn tất. Chưa xem chỉ tiêu nhiệt E3a.

Để tiếp tục trên máy khác. Đọc kèm [docs/03](03_quy_trinh_thi_nghiem.md) (cách chạy plan),
[docs/10](10_E3a_phan_tich_dinh_truoc.md) (phân tích E3a đã định trước) và
[paper/TODO.md](../paper/TODO.md) (việc còn lại của bài).

## 1. Trạng thái lúc bàn giao

- Board DM-MC02 đang chạy **firmware 0.2.7** (nạp 23/10, sha256 ELF bắt đầu bằng `c0946fa1031d15ef`),
  ở IDLE, sấy tắt. 0.2.7 sửa lỗi đọc lệnh `CTRL 10/11` và lệnh 9 tham số: mọi lần chạy HAC-Δu hoặc
  FC-Δu trên board trước 0.2.7 thực ra đã chạy PI.
- Nguồn bàn 24 V cố định (board đọc 23,76 V), phòng điều hòa 26 °C, **không có quạt**. R sấy đo
  bằng đồng hồ: 47,1 Ω.
- **E3a** (`bench/plans/E3a_4fam_noFF_24V.json`, phiên `data/20261023_134657_E3a_4fam_noFF_24V/`):
  5/20 lần đã chạy, khối 0 đủ 4/4 lần hợp lệ (`00_HACpure_r0`, `01_PI_r0_a2`, `02_HACpurePI4H_r0`,
  `03_FuzzypurePI4H_r0`). `01_PI_r0` hỏng do mất SWD lúc 14:32, giữ nguyên thư mục, bị loại.
  Script dừng lúc khoảng 17:40 vì ST-Link rớt khỏi USB lúc 17:14 (chi tiết ở docs/10, "Thay đổi
  sau khi viết"). **Chưa ai xem chỉ tiêu nhiệt của E3a**: giữ nguyên như vậy tới khi đủ 5 khối.
- Bộ slide báo cáo tiến độ: https://claude.ai/artifact/NSbxcJqgMh5W3CfKyWimoR (riêng tư).

## 2. Mang sang máy mới

Git **không** mang theo các thứ sau (`.gitignore`), phải chép tay:

| Chép | Vì sao |
|---|---|
| `firmware/build/imu_heater_rig.elf` và `.hex` | `run_plan.py --stlink` so flash của board với ELF này rồi mới chạy. **Không build lại**: trình biên dịch khác cho binary khác, thời gian DWT giữa các khối E3a sẽ không còn cùng một firmware |
| `data/20261023_134657_E3a_4fam_noFF_24V/` (13 MB) | `--resume` cần đúng thư mục phiên này (seed, thứ tự, các lần đã chạy) |
| `data/E3a_4fam_noFF_24V_console.log` | log console, để đối chiếu |

Không cần chép `data/openocd_*.log` (log OpenOCD, tới 115 MB mỗi phiên).

Mã nguồn có **115 file sửa hoặc mới chưa commit** (firmware, bench, plans, docs, paper, sim). Commit
trước rồi kéo về máy mới, hoặc chép cả thư mục repo.

Cài trên máy mới:
- Python 3.11 và `pip install -r requirements.txt` (numpy, scipy, matplotlib, pandas, pyserial,
  pyelftools).
- OpenOCD tại `~/.platformio/packages/tool-openocd` (cài PlatformIO rồi gói `tool-openocd`). Đường
  dẫn này nằm ở `OCD` trong `bench/stlink_smoke.py`; để chỗ khác thì sửa dòng đó.
- STM32CubeProgrammer (kiểm tra kết nối, nạp lại nếu cần).
- WSL với arm-none-eabi-gcc chỉ cần khi sửa firmware.

Máy nhanh hơn **không** rút ngắn E3a: mỗi lần chạy khoảng 40 phút, trong đó khoảng 25 phút là chờ
board nguội về mốc. Nên chọn máy cắm điện, có cổng USB ổn định và dây ST-Link ngắn, không qua hub:
hôm nay ST-Link rớt hai lần (14:32 lỗi giao tiếp SWD, 17:14 mất hẳn khỏi USB).

## 3. Kiểm tra trước khi chạy tiếp

```powershell
cd <repo>\bench
& 'C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe' -c port=SWD mode=HOTPLUG
python ..\tests\test_stlink_transport.py
python run_plan.py plans\E3a_4fam_noFF_24V.json --fake --speed 1000 --yes --repeats 1
```

Dòng đầu phải in `Device name : STM32H72x/STM32H73x`. Nếu `run_plan.py --stlink` báo
`Flash differs from imu_heater_rig.elf`, ELF chép sang không khớp board: chép lại đúng file, đừng
build lại. Nếu board đã bị nạp firmware khác thì nạp lại đúng file `.hex` đã chép:

```powershell
& 'C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe' -c port=SWD -w <repo>\firmware\build\imu_heater_rig.hex -v -rst
```

## 4. Việc còn lại, theo thứ tự

### 4.1. Chạy tiếp E3a (khoảng 11 h, 15 lần)

```powershell
cd <repo>\bench
python -X utf8 -u run_plan.py plans\E3a_4fam_noFF_24V.json --stlink --room 26 --yes `
    --resume ..\data\20261023_134657_E3a_4fam_noFF_24V --start 4 `
    --resume-reason "moved to another PC; ST-Link left USB at 17:14 during the cooldown before run index 4" `
    >> ..\data\E3a_4fam_noFF_24V_console.log 2>&1
```

- `--start 4` là lần thứ 5 (`HACpure` khối 1); các lần trước giữ nguyên. Không sửa file plan: nếu
  sha256 của plan khác lúc bắt đầu phiên, `--resume` từ chối chạy.
- Script tự lấy lại mốc nghỉ (khoảng 10 phút trở lên), tự khởi động lại OpenOCD khi mất link, ghi lần
  hỏng rồi chạy tiếp, dừng khi hỏng hai lần liền. Theo dõi các dòng `  -> ` trong log console.
- Dừng giữa chừng: xem dòng `[N/20]` cuối trong log, chạy lại lệnh trên với `--start N-1` (chỉ
  số tính từ 0). Lần nào đã có thư mục thì lần lặp lại thành `_a2`, không ghi đè.

### 4.2. Phân tích E3a (sau khi đủ 5 khối)

Theo đúng [docs/10](10_E3a_phan_tich_dinh_truoc.md), không đổi chỉ tiêu:

```powershell
cd <repo>\bench
python analyze_runs.py ..\data\20261023_134657_E3a_4fam_noFF_24V --r-heater 47.1 --ref PI --paired HACpurePI4H
python plot_e3.py ..\data\20261023_134657_E3a_4fam_noFF_24V --out ..\paper\generated\fig_e3a
```

- Kiểm tra trong `runs_metrics.csv`: `c_max_gap_s` ≤ 2 s ở mọi lần chạy hợp lệ; `ctrl_n` khoảng 700.
- Báo cáo: bảng từng lần chạy, `config_paired.md` (hiệu trong khối, khoảng tin cậy 95 %), DWT trung
  vị, lớn nhất và số mẫu mỗi họ (`ctrl_us_median`, `ctrl_us_max`, `ctrl_n`), số lần bị loại và lý do
  (`01_PI_r0`: mất SWD).
- Bảng và hình cho bài: `python -X utf8 paper/generated/refresh_e3a.py data/20261023_134657_E3a_4fam_noFF_24V`
  (từ thư mục repo). Ghi `paper/generated/tab_e3a.tex`, `tab_e3a_paired.tex`, `e3a_macros.tex`,
  `e3a_runs.csv`, `fig_e3a.pdf`; từ chối nếu họ nào chưa đủ 5 lần hợp lệ (`--allow-incomplete` để
  xem trước, chú thích sẽ ghi chưa đủ). Loại lần chạy theo đúng docs/10: trạng thái khác `ok` hoặc
  khoảng trống dòng `C` > 2 s. DWT gộp mọi mẫu của các lần hợp lệ.
- Đưa vào bài: thay các ô `\TBD` của bảng phần cứng trong `paper/sections/06_results.tex` và khung
  hình E3 bằng `tab_e3a`, `tab_e3a_paired` và `fig_e3a`; dòng chống nhiễu ghi "không đo (không có quạt)". Đánh dấu các mục tương
  ứng trong `paper/TODO.md`. Build: `cd paper; python -X utf8 build.py`.

### 4.3. E3c: HAC-Δu trên MCU so với trên PC (khoảng 3 h)

```powershell
python -X utf8 -u run_plan.py plans\E3c_HACdu_onboard_vs_pc.json --stlink --room 26 --yes --seed 20261024
```

Qua ST-Link, lệnh u từ PC trễ thêm tới khoảng 0,1–0,2 s so với chạy trên MCU; ghi điều đó khi so sánh.

### 4.4. E1: bước hở vòng (khoảng 4–5 h)

```powershell
python -X utf8 -u run_plan.py plans\E1_step_identification.json --stlink --room 26 --yes
cd ..
python bench\identify_logs.py --fit data\<phiên E1>\00_* data\<phiên E1>\01_* data\<phiên E1>\02_* `
    --val data\<phiên E1>\03_* data\heat\20261022_195804 --r-heater 47.1 --room 26
```

Chỉ để kiểm chứng mô hình (đường chậm qua board, hệ số tĩnh). **Không tune lại** bộ điều khiển trước
khi xong E3a: tham số đã đóng băng ở `sim/results/pure_pi4h_fc/tuned_params.json`.

### 4.5. E4: gyro theo nhiệt (khoảng 6 h, không ai chạm bàn)

```powershell
python -X utf8 -u run_plan.py plans\E4_gyro_HACdu.json --stlink --room 26 --yes
python analyze_gyro.py ..\data\<phiên E4>
```

Cần bàn cứng, không rung, phòng dưới 30 °C. Người dùng chưa quyết có đưa E4 vào bài không.

## 5. Đang chờ thiết bị hoặc người dùng

- **Hiệu chuẩn điện áp**: đo VCC_IN bằng đồng hồ khi board cấp điện; `--vcal <V_đồng_hồ / V_board>`
  cho các phiên sau, hoặc hiệu chỉnh năng lượng E3a khi phân tích (năng lượng tỉ lệ với V²).
- **E2 và nhiễu gió**: gắn quạt 5 V qua MOSFET vào PA2 (docs/01), cố định cách đảo IMU khoảng 10 cm.
- **E3b**: cần nguồn chỉnh được, đặt 21 V (`bench/plans/E3b_4fam_21V.json`, khoảng 26 h cho 5 khối).
- **Quyết định của tác giả** trong `paper/TODO.md`: tiêu đề và phạm vi (có E4 không), danh sách tác
  giả, tài trợ, kho dữ liệu công khai, template MDPI chính thức.
