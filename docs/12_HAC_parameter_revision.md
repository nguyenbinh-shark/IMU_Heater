# HAC: chiến dịch sửa tham số, giữ nguyên cấu trúc

Ngày 28/10/2026. Mục tiêu được người dùng yêu cầu: cải thiện HAC trên phần cứng để
thể hiện xu hướng tốt như mô phỏng khi so với các bộ khác; chỉ đổi các tham số/số
có ý nghĩa lý thuyết, không đổi cấu trúc bộ điều khiển.

## Phạm vi thay đổi

Chỉ tối ưu 9 tham số `[a_e,rho_ne,rho_pe,a_d,rho_nd,rho_pd,a_u,rho_nu,rho_pu]`
của `HACpurePI4H`, trong các giới hạn gốc `[0.02,0.98]`. Duy trì CTRL ID 10,
11 nhãn, bảng luật 11×11, nội suy song tuyến, bộ tích lũy/clamp, estimator 4 mẫu,
chu kỳ 1.28 s, miền vật lý và hệ số đầu ra gốc. Không thêm deadband, gain mới,
bộ lọc mới hoặc điều khiển boost. Không nạp firmware mới cho bước sửa tham số.

PI, FC và HAC-u giữ nguyên tham số gốc. Dữ liệu E3a và file tham số đóng băng gốc
không bị ghi đè. Kết quả mới không được tự đưa vào paper_v2 hoặc dùng để thay thế
các lượt E3a bất lợi. Chiến dịch này có thêm ngân sách tối ưu riêng cho HAC; không
được mô tả nó là so sánh với ngân sách tuning bằng nhau với các baseline cũ.

## Công việc offline đã làm

- `bench/hac_tuning_kernel.c` biên dịch trên PC cùng mã `controllers.c` nguyên bản.
  Driver mô phỏng đối chiếu với vòng lặp Python độc lập gọi cùng bản C cho đủ 4 bộ.
- Mô phỏng gồm lượng tử nhiệt, PWM nguyên count, nhiễu trước lượng tử, trạng thái
  board đã nóng/khởi động lạnh, sai lệch vật lý và các giá trị trễ trong miền khảo sát.
- Chỉ chọn theo objective trên training; cố định bộ tham số trước khi xem holdout.
  Giữ toàn bộ các ca không đạt, không bỏ seed bất lợi.
- V1 (`data/hac_robust_tune_20261028`) bị loại vì vọt lố lạnh tới 2.25 K trên holdout.
- V2 (`data/hac_robust_tune_20261028_v2`) bổ sung điều kiện lạnh/nóng, trễ và phạt
  vọt lố. Trên 32 ca holdout: RMS số đọc trung bình HAC mới 65.8 mK, PI 66.4 mK,
  FC 117.1 mK; A_u tương ứng 0.0248, 0.2222, 0.2615 phút⁻¹. Vọt lố lớn nhất
  HAC mới vẫn 1.625 K ở ca lạnh sai lệch mô hình; đây chỉ là ứng viên offline,
  không được gọi là controller đã sửa xong hoặc chiến thắng thống kê.

## Trình tự sau E1 đang chạy

`bench/hac_parameter_campaign.py` chờ HANDLE của tiến trình điều phối E1 hiện có;
không lấy ST-Link khi nó còn giữ board. Chỉ chuyển bước khi E1 đủ bốn lượt hợp lệ,
tiến trình cũ kết thúc sạch và có xác nhận IDLE/PWM 0/fan 0.

1. Fit mô hình bằng 3 bước E1, giữ staircase làm validation. Dừng để xem xét nếu
   RMSE validation M3 > 0.25 K hoặc kết quả không hữu hạn.
2. Tune lại đúng 9 tham số trên mô hình E1, ba seed DE 40/41/42, population 64,
   250 thế hệ. Duy trì baseline cũ và lưu ứng viên mới vào thư mục chiến dịch.
3. Kiểm tra bộ tham số đã làm tròn đúng 6 chữ số như lệnh truyền, với 24 ca mới
   board đã nóng. Gate: RMS <= 1.15 lần baseline tốt nhất trong PI/FC và A_u <=
   0.8 lần baseline tốt nhất; HAC không có ca chưa ready ở 900 s.
4. Chờ nền IMU/MCU phẳng 1200 s tại <= 0.01 K/phút. Chạy pilot một khối xáo thứ tự
   gồm HAC mới, HAC cũ, PI, FC và HAC-u; 900 s mỗi lượt.
5. Pilot đủ dữ liệu, mọi precondition đạt và có xác nhận tắt sấy mới xét gate:
   RMS HAC mới <= 1.15 lần PI/FC tốt nhất, A_u <= 0.8 lần tốt nhất, vọt lố <= 0.75 K,
   ready hữu hạn. Không đạt thì dừng, không âm thầm thay tham số/chạy bù.
6. Nếu pilot đạt, kiểm chứng riêng 5 khối xáo thứ tự gồm HAC mới, PI, FC, HAC-u,
   cùng tham số đã cố định trước pilot. Không đưa pilot vào kết quả kiểm chứng.

Chỉ gọi xu hướng kỹ thuật đạt nếu trên bộ kiểm chứng đầy đủ: RMS trung bình HAC
không cao hơn cả PI/FC, A_u thấp hơn cả hai; mọi lượt HAC vọt lố <= 1 K và >= 99.5%
số đọc cửa sổ cuối nằm trong ±0.5 K. Các điều kiện này chưa đủ tự khẳng định ưu thế
thống kê/quần thể: phải xem kết quả từng khối, hiệu ghép cặp và độ bất định trước khi
kết luận hoàn tất mục tiêu hoặc sửa bài báo.

## Giám sát vận hành

Host guard chỉ áp dụng khi plan mới khai báo `host_limits`: IMU <45 C, MCU <65 C,
23 < VCC_IN <25 V, telemetry phải tiến trong 3 s. Vi phạm hoặc precondition không
đạt thì dừng cả plan, đi qua cleanup xác nhận tắt sấy; firmware gốc vẫn giữ các
interlock riêng. E1 đang chạy đã nạp module cũ nên không thay hành vi phiên đó.

Các kiểm tra deadline, preflight duty và host guard đã chạy trên rig giả; có test
host guard ngắt trong khi đang sấy và không bắt đầu lượt kế tiếp. Kết quả giả/PC
không được dùng làm bằng chứng đáp ứng nhiệt phần cứng.

### Kiểm tra bổ sung trước khi nhận board (28/10, 14:57)

Gate hoàn tất nay kiểm tra cả phủ thời gian đầu/cuối (C đầu <= 2 s, C cuối >=
duration - 2 s) và duration thực trong metadata, không chỉ khoảng trống nội bộ.
`tests/test_hac_campaign_quality.py` có 7 kiểm tra: nhận log đầy đủ; loại cụt đầu,
cụt cuối, duration ngắn, sai tham số, sai controller ID, hoặc có fault dù status ok.
Đối chiếu lại trên E3a thực vẫn nhận đúng 20 lượt và loại đúng 3 attempt đã biết.

Chỉ thay observer đang chờ E1 (19256 -> 4224) để dùng mã đã bổ sung gate; không
dừng/thay tiến trình E1 24292 hoặc OpenOCD 22656. Observer mới và giới hạn thời gian
nằm tại `data/hac_parameter_campaign_20261028_145658/state.json`.

### Mở rộng kiểm tra nhiễu và sửa lịch mẫu offline (28/10, 15:11)

Bước E1 0.5% đã hoàn tất có độ lệch chuẩn số đọc sau bỏ xu hướng tuyến tính là
0.0664 K, tương quan bậc 1 khoảng 0.141 ở 300 s cuối. Đây là biến thiên số đọc,
gồm cả lượng tử và dao động vật lý, không phải phép hiệu chuẩn nhiễu riêng cảm biến.

`data/hac_colored_noise_20261028` kiểm tra V2 trên 96 ca mỗi bộ: ba mức sigma,
bốn mức tương quan AR(1), tám seed, kèm dao động phòng mô hình ±0.25 K/180 s.
HAC ứng viên vẫn ít hoạt động lệnh hơn nhiều và tốt hơn HAC cũ/FC, nhưng RMS không
luôn thấp hơn PI. Giữ toàn bộ kết quả này; không dùng nó để tuyên bố mục tiêu đạt.

V3/V4 là các vòng phát triển offline. Objective mới ưu tiên RMS thay vì thưởng
quá nhiều cho lệnh cực êm, và thêm nhiễu có tương quan nhẹ/vừa. Mô phỏng trạng thái
board đã nóng cũng đã sửa: không gọi controller một lần giả ở t=0 khi lần cập nhật
cảm biến đầu tiên còn chưa đến. Điều này chỉ sửa driver offline, không đổi controller.
Ba test trong `tests/test_hac_kernel_schedule.py` kiểm tra lịch mẫu và đối chiếu
driver C với vòng lặp Python độc lập gọi cùng mã C của đủ bốn bộ điều khiển.

Holdout V3/V4 được dùng trong phát triển, nên không coi đó là kiểm chứng mù cuối.
Sau E1, ứng viên sẽ được chọn theo training rồi mới mở holdout mới (base seed 81000),
và kiểm tra tham số truyền 6 chữ số trên một tập mới khác (base seed 91000). Chưa xem
các kết quả tương lai này. Các gate thử phần cứng và yêu cầu chỉ 9 tham số vẫn giữ nguyên.

Observer chờ được thay từ 4224 sang 24616 để nhận cấu hình mới, không tác động E1
hoặc OpenOCD. Trạng thái hiện tại: `data/hac_parameter_campaign_20261028_151056/state.json`.

### Kiểm tra cách nhận dạng trước khi E1 hoàn tất (28/10, 15:34)

Hai lượt E1 đầu đã hoàn tất và được dùng để thử đường xử lý log bước dài. Fit chỉ
hai bước khiến nhánh nhanh M3 ít được kích thích: R_hi tới khoảng 1.07 K/W thay vì
khoảng 21.3 K/W từ dữ liệu xung ngắn. Không coi từng tham số điểm là giá trị vật lý
đã xác định chắc chắn.

Fit chung phiên xung ngắn chính xác `data/heat/20261022_195804` với hai bước E1
cho R_hi khoảng 20.1 K/W. Trên cùng log không dùng để fit `heat/20261022_133418`,
giữ nguyên tham số vật lý và chỉ fit offset phiên như quy trình nhận dạng gốc:

| Training | RMSE kiểm tra (K) | Sai số đỉnh TB (K) |
|---|---:|---:|
| Hai bước dài E1 | 0.2418 | 0.3174 |
| Xung ngắn + hai bước dài E1 | 0.1767 | 0.1281 |

Đây là kiểm tra phát triển trên dữ liệu đã có, không phải validation cuối. Hai
thư mục `data/identified_E1_partial_20261028` và
`data/identified_E1_joint_partial_20261028` lưu các mô hình thử; không thay mô hình
đóng băng hoặc bài báo. Lượt staircase E1 vẫn chưa được dùng trong bước này.

Vì thế pipeline chính được cập nhật để fit chung phiên xung ngắn và ba bước E1,
giữ staircase làm validation trước tuning. Hash source `identify_logs.py` và các
CSV/JSON của phiên xung cũng được khóa khi observer bắt đầu. Chỉ thay observer
đang chờ; E1/OpenOCD hiện có không bị tác động. Trạng thái mới nằm tại
`data/hac_parameter_campaign_20261028_153340/state.json`.

### Phục hồi mốc nghỉ E1 thấp hơn mốc cũ (28/10, 15:46–15:54)

Đọc trạng thái qua một client TCL chỉ đọc của OpenOCD **đã chạy**, không mở thêm
adapter/OpenOCD, không đọc/di chuyển con trỏ TX: IMU 31.5 C, MCU khoảng 32.0 C,
24.09 V, seq/tick và heartbeat vẫn tiến, IDLE/PWM 0. Mốc E1 cũ là IMU 32.526 C;
do `wait_stable` kiểm tra `abs(T-reference)<=0.3`, nhiệt độ thấp hơn 32.226 C không
thể qua điều kiện, dù đã nguội. Chưa xác định sự dịch mốc là do môi trường hay do
mốc đầu còn dư nhiệt; không coi số đặt điều hòa là nhiệt độ phòng đo liên tục.

Sau khi gửi IDLE/FAN0 qua đường lệnh bình thường và xác nhận trạng thái mới, dừng
runner 24292 khi **chưa có lượt 1.5% nào bắt đầu**. Kiểm tra độc lập sau dừng vẫn
xác nhận tick tiến, IDLE/PWM0/FAN0, fault0. Bản ghi
`data/20261028_133922_E1_step_identification/host_stop_for_baseline_reset_20261028_154601.json`
phân biệt việc dừng tiến trình có kiểm soát này với cleanup bình thường của runner;
không giả tạo `FINAL_OFF` của runner cũ. Điều phối cũ ghi `failed/exit 15` đúng thực tế.

Smoke `data/stlink_20261028_154612` xác nhận lại flash khớp ELF, telemetry mới,
không lỗi và kết thúc IDLE/PWM0. Không nạp lại firmware. Giữ nguyên hai lượt E1 đã
hoàn tất, plan, session.json và mốc cũ. Hash các CSV/JSON của hai lượt được lưu ở
`data/E1_baseline_recovery_20261028_155215/preserved_completed_inputs.json`.

`bench/resume_e1_baseline.py` đang thực hiện:

1. Chờ nền mới phẳng 1200 s, cả IMU/MCU <=0.01 K/phút, sấy/quạt tắt.
2. `run_plan.py --resume <E1 cũ> --start 2`, ghi lý do và lấy lại reference qua
   cơ chế resume có sẵn; đo hai lượt còn thiếu, không đo lại/thay hai lượt cũ.
3. Chỉ báo complete khi đủ dữ liệu hợp lệ và cleanup mới xác nhận tắt sấy.

Giới hạn vận hành E1 phục hồi là 02:00 ngày 29/10 (UTC+7), trong giới hạn của goal
HAC đến 14:51 ngày 29/10; đây là thay giới hạn điều phối, không đổi thời lượng các
phép đo. Mốc room=26 C vẫn là điều kiện người dùng đã báo, chưa có nhiệt kế độc lập.

`wait_rest.py` bổ sung CSV `_live.csv` cập nhật mỗi 5 s và cleanup xác nhận trạng
thái mới. Kiểm tra fake cho cả nhánh phẳng và timeout đều có telemetry và verified
off. Điều kiện phẳng không bị nới. Thay đổi này là quan sát/điều phối, không phải
thay cấu trúc điều khiển. Trạng thái hiện tại:

- E1: `data/E1_baseline_recovery_20261028_155215/state.json` (PID 19468, rest 17008).
- HAC: `data/hac_parameter_campaign_20261028_155318/state.json` (PID 21612, chờ E1).

Lúc 16:12:38, cửa sổ nghỉ đủ 1200 s đạt tiêu chí phẳng (IMU trung bình
31.670 C, MCU 32.13 C); cleanup ghi `FINAL_OFF verified_off=true`, PWM/FAN/MODE
đều 0 và fault 0. Wrapper chuyển sang `resume_E1`, runner PID 18160,
OpenOCD PID 9468. Lúc 16:13 runner đang thu lại idle reference 600 s theo plan,
chưa bắt đầu lượt sấy thứ ba. Kiểm tra lại cả 8 CSV/JSON của hai lượt hoàn tất
vẫn khớp manifest bảo toàn. Đây là phục hồi thành công bước nghỉ, chưa phải kết
quả cải thiện HAC.

Runner chốt reference mới trong `resume_20261028_161250.json`: IMU
31.690563 C, MCU 32.124701 C, `stable=true`, cửa sổ 600 s; plan/ELF vẫn khớp.
Lượt `02_step_1p5pct_r0` bắt đầu ghi dữ liệu khoảng 16:26:55. Lệnh `DUTY 0.015`
được ACK lúc 16:27:57; G mới lúc 16:28:20 xác nhận mode OPEN, duty 150 count,
fan 0, fault 0, nguồn 24.086 V, IMU 41.75 C. Đây là xác nhận lượt nhận dạng đã
thực sự tiếp tục, chưa dùng lượt chưa hoàn tất để chấm kết quả hoặc tune HAC.

### E1 hoàn tất và phục hồi lỗi kiểm tra cổng (28/10, 19:58–20:01)

E1 phục hồi kết thúc lúc 17:51:31, đủ bốn lượt `status=ok`, tất cả
`precondition_met=true`; kiểm tra coverage/C-gap không loại lượt nào. Cleanup
17:51:28 ghi `verified_off=true`, mode/duty/fan/fault đều 0. Hai lượt đầu vẫn
khớp hash bảo toàn. Không dùng các chỉ tiêu RMS quanh 40 C của bài OPEN làm
điểm chất lượng điều khiển; chúng chỉ là đầu ra phụ của bộ tổng hợp kiểm tra log.

Supervisor cũ dừng lúc 17:51:33 với `TimeoutError('timed out')`, trước bước
nhận dạng. Khi kiểm tra lại lúc 19:58, không còn Python/OpenOCD sở hữu phiên.
Cổng 16666 bind độc quyền được: lỗi thuộc phép kiểm tra `connect(timeout=.5)`
trên Windows, không phải bằng chứng ST-Link còn bị chiếm. Thay bằng bind độc
quyền rồi đóng ngay; cổng có listener hoặc chỉ bind vẫn bị từ chối. Thêm
`--e1-complete` để chạy lại từ dữ liệu E1 đã hoàn tất, vẫn bắt buộc kiểm tra
state complete, đủ log, shutdown và quyền sở hữu cổng. Mười kiểm tra hồi quy
`test_hac_campaign_quality.py` đều qua, gồm ba trường hợp cổng và bảy trường
hợp chất lượng log. `git diff --check` qua.

Smoke `data/stlink_20261028_195954` kiểm tra lại board không sấy: telemetry
tick/seq mới, IMU khoảng 31.25 C, nguồn 24.09 V, mode/duty/fault 0 ở cuối.
Không nạp firmware và không thay mã/param điều khiển. Đối chiếu 22 hash đầu
vào E1 đều khớp. Trong 58 source/input cũ chỉ script điều phối đổi như mô tả;
supervisor mới khóa manifest mới thay vì sửa manifest cũ.

Phiên mới `data/hac_parameter_campaign_20261028_200049`, supervisor PID 17052,
đã thực sự khởi chạy `identify_E1` PID 7204 lúc 20:00:54. Fit chung xung ngắn
và ba bước E1; staircase làm validation theo kế hoạch. Giữ nguyên giới hạn
29/10 14:51:17 UTC+7 và tất cả gate trước tuning/pilot/validation. Pointer
`tmp/current_hac_campaign.txt` trỏ phiên này. Chưa có kết quả HAC cải thiện.

### M3 không qua gate; thử fit nền có ràng buộc (28/10, 20:05–)

M3 mới có RMSE trên staircase 0.267883 K, vượt gate 0.25 K; supervisor dừng
đúng quy định trước tuning. M1/M2 lần lượt 0.273780/0.257157 K. Không đổi gate.
M3 fit sinh `c_b=1347`, `r_ba=0.2022`, P_self suy ra 67.6 W. Các tham số chậm
không nhận dạng riêng được theo Jacobian; không diễn giải 67.6 W là công suất
board đo được và không dùng mô hình này để chạy Monte Carlo vật lý/tuning.

Nền trước sấy của ba E1 lần lượt khoảng 32.427/32.080/31.757 C (5–50 s),
trong khi ambient hiệu dụng trung bình fit là 33.24 C. Mỗi lượt bước dài có
ambient/offset tự do có thể bù gain và trạng thái đầu; đây là một cơ chế sai lệch
cần thử, chưa phải nguyên nhân vật lý duy nhất đã chứng minh.

`bench/identify_hac_anchored.py` là thử nghiệm offline riêng, giữ nguyên tool
nhận dạng đóng băng và log cũ. Chỉ fit M3 trên xung ngắn + ba bước E1; với E1,
ambient nằm trong ±0.3 K của median 5–50 s trước sấy. Phiên xung ngắn vẫn cho
ambient tự do vì ban đầu chưa cân bằng. R_ba cố định 10 K/W để chọn một tọa độ
trong họ mạng nhiệt không nhận dạng riêng; đây là giả định quy ước, không phải
đo điện trở nhiệt. Các hệ số còn lại và trạng thái đầu vẫn fit từ tập training;
ba khởi tạo theo C_b, chọn bằng RSS training. Không đổi thuật toán HAC.

Staircase E1 đã được xem để chẩn đoán, nên đối với quy trình fit sửa này chỉ
còn là dữ liệu phát triển. Nếu kết quả khả quan, cần khóa mô hình rồi đo một
bài hở vòng kiểm chứng mới; không gọi việc qua lại staircase cũ là validation
độc lập. Fit đang chạy PID 25152, pointer `tmp/current_hac_anchored_fit.json`,
thư mục `data/hac_anchored_identification_20261028_200944`. Lượt prototype
20:09:09 đã dừng sớm để sửa export dataclass immutable, không tác động board.

Fit có neo nền hoàn tất 20:10:57, cả ba khởi tạo cho cùng RSS ~182.4883.
Staircase cũ với ambient/b0 fit riêng có RMSE 0.111844 K. Dùng chỉ nền trước
sấy (trung bình 5–50 s = 31.80556 C) và b0=0 cho RMSE sau bật sấy 0.304979 K,
bias +0.268962 K; ambient fit từ toàn đáp ứng là 31.49009 C. Phải phân biệt
hai kết quả này: 0.111844 K là sai số có điều kiện theo offset đã fit, không
phải dự báo tuyệt đối độc lập. Không nhận mô hình chỉ vì số này qua 0.25 K.
Tham số tọa độ mới r_ha~2025, r_hb~72.68, c_b~27.36, delay~0.3012 s;
P_self~0.6297 W vẫn là đại lượng suy ra theo quy ước mạng, không phải đo công suất.

`bench/validate_hac_model.py` khóa model và plan trước đo, nghỉ phẳng 1200 s
rồi lấy reference 600 s và kiểm tra precondition theo runner. Một lượt OPEN
2460 s đổi duty tại 60/660/1260/1860 s theo thứ tự 0.0075/0.0125/0.005/0.015.
Giới hạn host: IMU 50 C, MCU 65 C, V 23–25, tuổi telemetry tối đa 3 s;
require_precondition=true. Mô hình vật lý cố định; chấm chỉ dùng nền 5–50 s
trước sấy, trạng thái đầu cân bằng, không fit ambient/b0 từ phần đáp ứng sấy.
Gate RMSE sau bật sấy <=0.25 K; lưu cả RMSE toàn lượt, bias, từng đoạn và
chuỗi dự báo. Nếu không qua, dừng review, không tự chạy tuning/pilot.

Phiên prospective `data/hac_model_validation_20261028_201416` đang chạy,
wrapper PID 24364, rest PID 18052, OpenOCD PID 22656. Pointer
`tmp/current_hac_model_validation.json`; hạn runner 29/10 02:00 UTC+7. Lúc
20:14:56, CSV live mới xác nhận IMU 31.375 C, V 24.088, mode/duty/fan/fault 0.
`frozen_inputs.json` và `additional_source_hashes.json` giữ provenance model,
plan, firmware và các hàm đọc/chấm dữ liệu. Kết quả fit cũ/phiên fail giữ nguyên.

`bench/hac_after_model_validation.py` đã được chuẩn bị và chạy lúc 20:21 để
chờ đúng handle của wrapper prospective PID 24364, không mở SWD thứ hai.
Supervisor PID 1948, thư mục `data/hac_parameter_campaign_20261028_202107`,
pointer `tmp/current_hac_campaign.txt`; hạn chung vẫn 29/10 14:51:17 UTC+7.
Chỉ sau state complete + model_gate_passed + verified_off, hash model/source/raw
khớp và recompute score từ log gốc mới tạo accepted_model và chạy tuning.
Physical parameters không fit lại trên lượt prospective. Bộ kiểm tra đã xác
nhận từ chối trạng thái phiên live chưa xong, gate fail và shutdown chưa xác nhận.

Pipeline dùng lại chín tham số SQM, các seed/gate mô phỏng, pilot và năm khối
đã định ở trên. Kiểm tra độc lập 24 trường hợp dùng tham số làm tròn đúng wire;
hash plan/candidate được khóa trước đo. Trước pilot phải có nghỉ phẳng và
FINAL_OFF verified. Pilot không đạt thì dừng, không gom pilot vào năm khối cuối.
Tất cả tham số đối chứng lấy từ file tuning gốc, FF/BOOST off, firmware nguyên
bản. Trạng thái `validation_complete` chỉ là đầu ra kỹ thuật để root kiểm tra
đường cong, dữ liệu ghép cặp và bất định; không tự đánh dấu goal đạt.

Prospective: nghỉ 1200 s đạt lúc 20:34:40 (IMU trung bình 31.434 C,
MCU 31.91 C), `FINAL_OFF verified_off=true`. Runner đo PID 11516, OpenOCD
2684, đã lấy reference IMU 31.388 C / MCU 31.83 C và chuyển qua precondition.
Lượt mới tại `20261028_203452_E1b_frozen_model_prospective_validation/00_staircase_fresh_r0`
bắt đầu ghi G khoảng 20:48:58. G mới lúc 20:50:07 xác nhận OPEN, duty 75,
fan/fault 0, nguồn 24.087 V, IMU 33.375 C; duty 0.75% đã thực sự được áp dụng.
Chỉ đọc telemetry để giám sát; chưa chấm phần đáp ứng chưa hoàn tất, không
fit lại mô hình hoặc dùng nó chọn tham số khi prospective chưa qua gate.

### Prospective thất bại, kiểm tra trôi nhiệt chậm (28/10, 21:30–)

Lượt prospective hoàn tất đủ thời lượng, status ok, precondition true,
C/G không lỗi; cleanup 21:30:00 verified_off=true (mode/duty/fan/fault 0).
RMSE sau bật sấy 1.240739 K, bias -1.046382 K, không qua gate 0.25 K.
RMSE bốn đoạn lần lượt 0.155700/0.985937/1.415486/1.774953 K. Supervisor
1948 dừng trước tuning đúng quy định; không chấp nhận model và không nới gate.

Đây là sai lệch tăng chậm, không chỉ sai offset ban đầu: ở các cửa sổ cuối
đoạn, error khoảng -0.076/-1.176/-1.492/-1.867 K; MCU từ ~31.75 lên ~35.67 C.
Tương quan error với MCU khoảng -0.914, chỉ là chẩn đoán, không chứng minh
nguồn nhiệt duy nhất. Đọc `rig.c` cho thấy gyro 1 kHz, poll/sense/telemetry vẫn
chạy ở cả IDLE và OPEN; chỉ MODE_CTRL có nhánh update controller riêng.
Chưa có bằng chứng để quy lỗi cho workload IDLE/OPEN hoặc nhiệt độ phòng.
Đã hỏi người dùng có nhiệt kế phòng độc lập hay chỉ có số đặt điều hòa; chưa
coi số 26 C là một trace ambient đo liên tục.

Plan mới `bench/plans/E1c_zero_heat_drift.json`: IDLE 900 s -> OPEN DUTY0
900 s -> IDLE 900 s, telemetry giống nhau, không quạt. Không yêu cầu nền đã
cân bằng vì mục đích là chẩn đoán trôi/cooling; precondition=None được lưu
đúng trạng thái và không dùng lượt này như phép so sánh controller.
Guard host `max_duty_cnt=0` dừng nếu có bất kỳ count sấy nào; temperature,
voltage và telemetry guards vẫn bật. Đây chỉ là guard host, không sửa mã
điều khiển firmware. Bốn kiểm tra `test_plan_host_guards.py` đều qua, gồm
shutdown đang sấy trên fake rig và nhánh duty0/duty>0. Bản run_plan trước
thay guard được lưu trong prospective/source_snapshots với hash gốc
8a428fa7ea7c409804909697366aaae9913c797e12818bed5d449e5b302661c7,
không sửa manifest hoặc kết quả cũ.

Phiên zero-heat: `data/zero_heat_drift_20261028_213733`, PID 12984,
OpenOCD 16336, pointer `tmp/current_zero_heat_drift.json`. G mới 21:37:51:
IMU 33.25 C, MCU 33.239 C, V 24.085, mode/duty/fan/fault đều 0; đang đoạn
idle_before, board tự nguội sau lượt trước. Không nạp firmware hoặc đổi SQM.

### Prototype mô hình bốn nút, controller giữ nguyên (28/10, 21:42–)

`bench/identify_hac_four_node.py` thử mạng nhiệt thụ động h/i/b/m: vùng sấy,
lõi IMU, board cục bộ, phần board chậm gần MCU. Đây là mô hình vật lý offline,
không phải sửa cấu trúc HAC. Bốn trạng thái có C/R dương, đường h-i/h-b/b-m,
h-ambient và m-ambient. C_i cố định 0.05 như trước; fit tám hệ số nhiệt và trễ.

Training chỉ gồm xung ngắn 22/10 và ba bước E1 28/10, không thêm staircase
vào hàm cost. MCU được làm trơn 2 s; baseline MCU dùng riêng cửa sổ 5–50 s
trước sấy, residual MCU có trọng số 0.5 khai báo trước xem kết quả development.
Baseline IMU của E1 ràng buộc ±0.3 K; offset trạng thái ẩn ban đầu được fit.
Ba khởi tạo theo C_m, chọn bằng RSS training; các staircase cũ và prospective
đã thất bại chỉ là development checks, vẫn cần một kiểm chứng mới nếu chọn M4.

Prototype PID 16880, `data/hac_four_node_20261028_214219`, pointer
`tmp/current_hac_four_node.json`. Kiểm tra độc lập đáp ứng modal với scipy.expm
ZOH, có nhiệt ẩn ban đầu và hai thang thời gian chậm, khớp tới 1e-9; xác nhận
cực âm cho các trường hợp kiểm tra. Đây chỉ là kiểm tra bộ tính số, chưa chứng
minh mô hình đúng board. Lúc 21:44:48 process fit còn sống và CPU tăng 40.14 s
trong cửa sổ chờ 40 s, chưa xuất kết quả; không restart vì log tạm chưa có dòng.
Phiên zero-heat cũng còn sống, G mới tuổi <1 s: duty/fan/mode/fault 0.

### Kiểm tra kết quả đã hoàn tất (29/10, sáng)

Kiểm tra tiến trình hệ điều hành lúc khoảng 08:37 UTC+7: không còn runner,
fit hoặc OpenOCD của thí nghiệm; Python PlatformIO của VS Code không phải
runner. Zero-heat hoàn tất cả ba lượt status=ok, FINAL_OFF lúc 28/10
22:22:56.574244+07:00 xác nhận duty/fan/mode/fault=0. Đây là lần xác nhận
phần cứng cuối trong log, không phải telemetry mới sáng 29/10.

`bench/analyze_zero_heat_drift.py` phân tích đúng khoảng device_t0/t1,
lưu kết quả và hash raw vào `data/zero_heat_drift_20261028_213733/analysis.json`.
Cả ba lượt đều duty=0, fan=0, fault=0; G liên tục cách 20 ms,
C max gap 1.32 s, nguồn trong khoảng 24.065–24.110 V. Trung bình IMU
120 s đầu/cuối: IDLE trước 33.331/33.227 C; OPEN0 33.257/33.278 C;
IDLE sau 33.303/33.409 C. Nhiệt tăng cả khi trở về IDLE, nên chuỗi này
không chứng minh riêng OPEN gây trôi. Thiết kế tuần tự không ngẫu nhiên
và chưa cân bằng nhiệt, không dùng làm so sánh controller hoặc chứng minh
nguyên nhân môi trường. Người dùng xác nhận không có nhiệt kế phòng độc lập;
26 C chỉ là điều kiện đã báo, không phải chuỗi đo ambient.

M4 fit kết thúc 28/10 21:53:34, development RMSE trên prospective cũ
1.240542 K, gần như M3 1.240739 K; r_bm khoảng 99999.44 sát biên trên.
Không chấp nhận M4 và không tuyên bố mô hình đã được xác thực. Campaign
20261028_202107 vẫn stopped_for_review trước tuning, không có thử nghiệm
HAC tham số mới. Mục tiêu cải thiện HAC trên phần cứng vẫn chưa hoàn tất;
không dùng trạng thái hoàn tất thu thập dữ liệu để kết luận HAC đã sửa xong.

### Chuẩn bị offline trước khi kết nối lại (29/10, 08:37–)

No-heat smoke sáng 29/10 thất bại ở mở adapter (`Error: open failed`), trước
khi gửi lệnh RAM. Windows PnP không thấy ST-Link/STM32. Người dùng cho biết
sẽ kết nối sau 10:30 và yêu cầu làm phần khác trước. Không thử lại phần cứng
trước thời điểm đó; hiện không có telemetry mới để xác nhận trạng thái board.

`bench/tune_hac_surface.py` thử thiết kế mặt HAC theo độ nhạy vận tốc PI
của đối chứng gốc (k_e=0.0064820, k_d=0.1064624), chỉ chín SQM. Đây chỉ là
tham chiếu thiết kế: estimator bốn mẫu và thời điểm cập nhật khác PI. Ba seed
61/62/63 chọn theo loss hình học, làm tròn sáu chữ số trước kiểm tra.
`data/hac_surface_design_20261029` và `hac_surface_qualification_20261029`
lưu đầy đủ kết quả. Candidate này bị loại khỏi pilot: native C/Python khớp
3.86e-6 u nhưng stress warm RMS 164–167 mK, bias dương ~141–144 mK;
không chấp nhận chỉ vì tín hiệu điều khiển êm hơn.

Ứng viên V4 đã có từ 28/10 được làm tròn và kiểm tra riêng, không sửa nguồn
candidate gốc: `data/hac_v4_rounded_20261029`,
`data/hac_v4_qualification_20261029`. Native C/Python max difference
6.83e-6 u trên 1800 mẫu có lượng tử hóa, ramp, giữ mẫu và bão hòa. Stress
hai mô hình chưa được xác thực, mỗi mô hình 24 warm + 6 cold: warm RMS V4
63.458/61.364 mK, PI 60.435/59.512 mK; TV/min V4 .014921/.014736 so với
PI .180344/.182209. Warm OS max .375/.500 K. Cold OS max 1.125/1.625 K,
nên chưa có bằng chứng tốt ở khởi động nguội hoặc trên board.

`bench/hac_direct_parameter_pilot.py --stage prepare` đã tạo
`data/hac_direct_pilot_20261029`: protocol, pilot 5 bộ (V4, PI, FC, HAC-u,
HAC cũ), validation 5 khối x 4 bộ (không HAC cũ), hash khóa trước đo và state
`ready_offline`, hardware_started=false. Đây là protocol thử tham số trực
tiếp riêng, không bỏ qua/đổi nhãn gate mô hình đã thất bại. Pilot là exploratory,
không gộp vào validation. Entry chỉ sau 10:30, smoke mới, nghỉ phẳng 1200 s
và reference/precondition bắt buộc. Đối chứng giữ nguyên; firmware/ELF và chín
SQM là phạm vi bất biến. `cooldown_fan=0` mới ở host runner cho phép nguội
thụ động; plan cũ vẫn mặc định FAN1 khi cooldown. Không đổi mã firmware.

Kiểm tra đã chạy qua unittest vì môi trường không cài pytest: 5 host guards
(gồm cooldown thụ động và tương thích mặc định), 10 quality/port campaign,
3 entry guards (không mở hardware trước giờ kết nối, source đổi, pilot fail).
Toàn bộ hash của pilot khớp sau chuẩn bị; git diff --check sạch.

Trong thời gian offline, `bench/tune_hac_multimodel.py` chạy thêm ba seed
71/72/73, 250 thế hệ x population48, chỉ chín SQM như cũ, hai mô hình
exploratory. Loss RMS có phạt worst-case overshoot .75 K cả cold/warm;
24 training cases, candidate chọn bằng training rồi khóa trước 96 holdout cases
mới. Không dùng holdout để chọn winner, không nhận mô hình là đã validated.
Pointer `tmp/current_hac_multimodel.json`, PID ban đầu 6028,
`data/hac_multimodel_tune_20261029_085237`. Lúc 08:53:15 process được xác
nhận còn sống, 3072 evaluations; chưa có kết quả để thay V4 hoặc chạy thật.

### MM hoàn tất và khóa pilot riêng (29/10, 08:58–09:02)

PID6028 kết thúc, state offline_complete lúc 08:58:17; 36145 evaluations,
ba seed 71/72/73. Winner seed71 được chọn bằng training loss trước khi sinh
96 trường hợp holdout mới. Chín số wire:
`[.897174,.836104,.766030,.221416,.674092,.489982,.037427,.092349,.922587]`.
Cost trước/sau làm tròn .998058/1.001648; mọi đánh giá tiếp theo dùng wire.

Trên holdout mới (32 warm +16 cold mỗi mô hình): warm RMS MM 66.710/63.809
mK, PI 60.762/58.077 mK, V4 64.830/60.114 mK. Cold RMS MM 91.400/80.373
mK so với PI 99.373/80.434 mK. Cold OS max MM .75/.75 K, V4 1/1.375 K.
TV/min warm MM .040098/.037987 so với PI .182700/.179029. Đây vẫn là
stress mô phỏng; MM chưa thắng PI về RMS warm, không tuyên bố tốt hơn tổng thể.

Kiểm tra C/Python MM độc lập max difference 3.10e-6 u. Bộ stress riêng
`data/hac_multimodel_qualification_20261029` qua ngưỡng vào pilot warm:
RMS 68.501/65.677 mK so với PI 60.435/59.512 mK, TV .041704/.040681,
ready hữu hạn, overshoot trong giới hạn. Chỉ dùng kiểm tra này để cho phép
pilot exploratory; không thay tiêu chí validation cuối (RMS phải <= cả PI/FC).

Ưu tiên thử MM vì giảm worst-case quá điều chỉnh khi vẫn qua gate warm,
không thay V4 trong thư mục cũ. `data/hac_direct_MM_pilot_20261029` có
pilot 5 bộ, validation 5x4, protocol và review figure đã kiểm tra hình ảnh.
Script chuẩn bị chung chứa ghi chú cold của V4; bước chuẩn bị bổ sung
`tmp/finalize_hac_mm_pilot.py` sửa đúng metadata MM rồi khóa hash một lần
trước bất kỳ phép đo nào, không đổi tham số/plan/gate. Toàn bộ hash khớp.
Pointer thực sự cần dùng tiếp: `tmp/current_hac_ready_pilot.json`, state
ready_offline, hardware_started=false; không coi đây là PID runner đang sống.
V4 tại `data/hac_direct_pilot_20261029` vẫn giữ nguyên để đối chiếu/dự phòng.

Không mở lại ST-Link sau người dùng báo sẽ kết nối sau 10:30. Bước tiếp theo
là kết nối thật, smoke no-heat mới, nghỉ phẳng, rồi pilot MM; chưa có kết quả
phần cứng mới và mục tiêu cải thiện HAC vẫn chưa hoàn tất.

### Kiểm tra trọn luồng và phân tích độc lập trên dữ liệu giả (29/10, 09:03–09:20)

Đã chạy chính hai plan MM đã khóa qua `run_plan.py --fake --speed 1000`,
không sửa thời lượng 900 s hoặc precondition: pilot 5/5 và validation 20/20
status=ok, tất cả precondition=true, từng phiên có FINAL_OFF xác nhận
mode/duty/fan/fault=0 **trên FakeRig**. Các phiên nằm riêng trong
`tmp/hac_MM_full_fake_check_20261029` và
`tmp/hac_MM_validation_fake_check_20261029`; session.json fake=true rõ ràng.
Đây chỉ là kiểm tra phần mềm, không phải thêm 25 lượt thí nghiệm thực.

`bench/review_hac_session.py` bổ sung kiểm tra độc lập sau hoàn tất phiên:
G và C đủ cửa sổ, timestamp tăng/không gap>2 s, mode3/controller/SP/FF đúng,
quạt=0, fault=0, giới hạn nguồn/nhiệt, C.seq liên tiếp, actual PWM khớp u
trong sai số lượng tử 1 count, metadata/precondition và shutdown sạch.
Session giả bị từ chối mặc định; muốn kiểm tra phần mềm phải --allow-fake,
báo cáo/đồ thị ghi lớn FAKE SOFTWARE TEST ONLY. Thiếu cờ fake/real boolean
cũng bị từ chối, không tự coi metadata thiếu là dữ liệu phần cứng.

Chín unit checks qua, gồm sai SP, FAN>0, MODEIDLE trong cửa sổ, sai PWM,
mất C.seq, G cụt đuôi, từ chối fake và thiếu provenance. Full validation giả
qua audit 20 lượt với đúng 5 cặp mỗi đối chứng, xuất khoảng t theo từng khối
so với PI và FC, không coi 700 mẫu trong một lượt là 700 lần lặp độc lập.
Đã kiểm tra hình pilot/block4, nhãn fake và trục actual PWM. Hash raw/source
của review validation hiện khớp; hash hai plan/candidate/firmware cũ vẫn khớp.
Không diễn giải thứ hạng hoặc CI giả như bằng chứng cải thiện HAC ngoài thực tế.

`parameter_card.md`, `hedge_weights.csv`, `semantic_centers.csv` tại folder
pilot MM ghi chính xác chín số wire và kiểm tra SQM: mọi mu>0, tổng L/P/M/V
cho mỗi biến bằng 1, 11 nút tăng nghiêm ngặt. Giới hạn miền, theta, rule,
estimator, accumulator và firmware không đổi. Tính hợp lệ SQM không phải
chứng minh ổn định vòng kín vật lý. `independent_review_requirements.json`
khóa hash checker và thẻ tham số bổ sung mà không sửa manifest plan đã khóa.
`offline_software_checks.json` tổng hợp riêng kết quả phần mềm giả.

Tất cả job kiểm tra offline trên đã kết thúc. Không mở lại ST-Link trước
10:30 theo thời điểm người dùng dự kiến kết nối; hardware_started vẫn false.
Việc còn thiếu là pilot và validation thật sau kết nối, không phải thêm dữ
liệu giả hoặc tự cập nhật paper bằng kết quả mô phỏng này.

### Kết nối thật trở lại, chờ nguồn sấy (29/10, 11:41–)

Người dùng báo đã kết nối STM32. Lúc 11:41 kiểm tra không có runner/OpenOCD
khác, tất cả hash plan/candidate/firmware khớp. Đã khởi động supervisor
pilot MM PID12980, stop-at vận hành 30/10 23:00 UTC+7, log
`data/hac_direct_MM_pilot_20261029/supervisor_pilot_20261029_114214.log`.
Không nạp lại firmware; smoke đọc so khớp flash với ELF khóa trước khi gửi
lệnh qua RAM, hoàn tất tại `data/stlink_20261029_114219`.

Smoke có nhiệt độ hợp lệ, temp_fail=0, fault=0, MODEIDLE và PWM0. Tuy nhiên
VCC_IN chỉ ~2.707–2.712 V, chưa phải nguồn 24 V; không có thử sấy. User đã
được yêu cầu kiểm tra/bật nguồn bàn vào XT30/VCC_IN, giữ quạt tắt. Không
coi việc ST-Link đọc được board là đã đủ điều kiện chạy thử điều khiển.

Supervisor chuyển sang wait_rest PID23928, đang đo không sấy. Ghi nhận
11:44:09.493984: IMU27.25 C, MCU40.931 C, V2.709, duty/fan/mode/fault0,
CSV mới tuổi <1 s lúc kiểm tra. Cả supervisor và child còn sống bằng handle
Windows. Chưa có lượt so sánh nào bắt đầu. Không mở phiên SWD thứ hai.
`tmp/current_hac_live_pilot.json` ghi rõ waiting_for_24V_during_no_heat_rest;
nguồn cấp phải được đo đúng điều kiện trước bước chạy trial. Log nghỉ hiện
tại chứa đoạn nguồn chưa đạt, phải giữ provenance và kiểm tra cửa sổ ổn định
sau khi cấp 24 V; không dùng đoạn này như dữ liệu kiểm chứng mô hình/so sánh.

### Kết thúc phiên chờ thiếu nguồn, cần nối lại USB probe (29/10, 11:49–11:58)

Nguồn vẫn 2.709 V qua các lần kiểm tra; chưa có lượt so sánh nào bắt đầu.
Đã xác minh handle, command line và toàn bộ cây tiến trình thuộc supervisor
12980 (wait_rest23928, OpenOCD5688 và conhost riêng), sau đó dừng cây này
khi 12 mẫu liên tiếp đều mode/duty/fan/fault=0, điện áp<23 V, cửa sổ nghỉ
chưa đủ1200 s nên chưa thể chuyển sang trial. Mẫu cuối được xác nhận trước
dừng: 11:50:25.722859 UTC+7, IMU27.75, MCU41.336 C, V2.709, duty/fan0.
Lệnh stop đầu tiên bị assert chặn do chưa nhận diện conhost trong cây;
không dừng gì ở lần đó. Sau inventory, chỉ dừng đúng cây đã xác minh.

Đây là host stop khi IDLE; hook finally của wait_rest không chạy. Không tạo
FINAL_OFF giả cho phiên bị dừng. Hai kiểm tra no-heat sau dừng chưa nối lại
được SWD (init mode failed), nên chưa có phép đo off mới sau stop. Không
diễn giải mẫu off trước stop thành xác nhận trực tiếp trạng thái hiện tại.

Một lần OpenOCD báo version/VID bất thường, lần sau trở lại V2J37S7,
VID0483:3748. PnP chỉ thấy một STM32STLink, không có bằng chứng hai probe.
STM32CubeProgrammer2.22 -l báo DEV_USB_COMM_ERR và không đọc được SN/FW.
Không còn OpenOCD/Programmer hoặc runner thí nghiệm sống. PID23928 đã được
Windows dùng lại cho chrome.exe, không phải wait_rest; tuyệt đối không đợi
hoặc dừng PID cũ chỉ dựa vào số PID. Đã đối chiếu command line trước khi
ghi nhận owner cũ kết thúc, không tác động Chrome.

Người dùng được yêu cầu rút/cắm USBSTLink, giữ chắc SWD/GND và bật24V ở
XT30/VCC_IN, sau đó kiểm tra no-heat mới. `host_stop_result_20261029.json`
ghi reason, last off sample, post_stop_live_off_verification_succeeded=false.
State/pointer hiện blocked_hardware, active_owner_pid=null, requires_new_attempt_dir=true.
Khi nối lại phải dùng thư mục attempt mới, giữ nguyên tham số/plan và bảo
toàn toàn bộ rest/log lỗi của lần này; không chạy lại vào cùng file rest.log.

### Người dùng nối lại, kiểm tra đầu dò riêng (29/10, 13:30–)

User yêu cầu kiểm tra STM32 sau khi đã kết nối lại. Không có runner/OpenOCD
hoặc debugger khác giữ đầu dò (hai Python PlatformIO Home không phải owner).
Đã thử no-heat mới tại `data/stm32_reconnect_20261029_133047`; transport
không init được nên chưa tới bước verify flash hoặc gửi lệnh RAM/đo nhiệt.
OpenOCD báo V0J8S0/APIv0/VIDPID0000:0000 bất thường và unable to connect.

PnP vẫn nhận một STM32STLink VID0483/PID3748. Công cụ hãng CubeProgrammer
2.22 liệt kê DEV_CONNECT_ERR, FW rỗng; HOTPLUG100kHz cũng DEV_USB_COMM_ERR.
Chưa có bằng chứng kết luận STM32 hỏng hoặc có hai adapter. Không đọc được
nguồn hay PWM hiện tại; không thay dữ liệu off/2.709V cũ thành đo hiện tại.
Không có lượt so sánh mới, không nạp firmware, không thay tham số HAC.

Đã yêu cầu user ngắt nguồn board, tách ST-Link khỏi cả USB và cáp target,
rồi cắm riêng ST-Link vào USB để kiểm tra đầu dò trước khi nối lại board.
`tmp/latest_stm32_reconnect_check.json` và `check_result.json` ghi rõ
firmware_verified=false, target_telemetry_read=false, current_heater_off_verified=false.
Đây là yêu cầu thao tác phần cứng còn thiếu, không phải xin quyền đổi thuật toán.

### Probe-only isolation recovered communication (29/10, 14:54 UTC+7)

User confirmed board power off and target cable disconnected, with ST-Link
connected to USB alone. Official STM32CubeProgrammer 2.22.0 probe listing
returned serial 37FF71064E573436238B1143 and firmware V2J37S7, without a USB
communication error. Raw output and prior reconnect status are preserved in
data/stlink_probe_only_20261029_145451. This confirms probe communication
in the isolated condition; target MCU, firmware, supply and heater state
have not been read in this check. It does not identify the earlier fault
or establish target health. No firmware flash, RAM command or heating.

Requested reconnect: unplug probe USB, restore SWD/GND as before, supply
24 V to board, reconnect probe USB, retain no fan. Await physical confirmation
before opening target session; verify fresh no-heat telemetry and voltage,
then use a fresh campaign attempt directory for the frozen MM pilot.

### Target reconnected with measured heater supply (29/10, 15:01 UTC+7)

User confirmed restoring SWD/GND and 24 V supply, no fan. No competing debug
owner was present. Fresh no-heat check data/stlink_20261029_150130 passed
flash/ELF verification, valid IMU 31.25-31.50 C, measured VCC_IN about 23.92 V,
zero fault/temp_fail, MODE IDLE and actual PWM0 including final off readback.
No firmware flash was needed. Probe-only recovery did not by itself establish
the cause of the earlier USB failures.

New attempt data/hac_direct_MM_pilot_attempt_20261029_150231 preserves the
failed preheat attempt. All parent frozen manifest and independent review
hashes matched before launch. Pilot/validation plans, MM candidate, protocol
and evidence card copied byte-for-byte; campaign-local hash paths rebased,
original manifest retained. Supervisor PID24972 launched at 15:02:43 UTC+7,
stop-at operational 30/10 23:00 UTC+7. Sequence remains fresh no-heat check,
1200 s flat no-fan rest, then randomized five-controller pilot, followed by
root raw-data review before any independent validation. No controller structure
change; no comparison result claimed at launch.

At 15:03:44 UTC+7 the new wait_rest live CSV was fresh (<1 s when checked):
IMU31.75 C, MCU32.429 C, VCC_IN23.916 V, mode/duty/fan/fault all0.
Supervisor24972, wait_rest23772 and owned OpenOCD26492 verified by fresh
command lines and process identity. Completed comparison runs: 0/5; current
stage rest_before_pilot. This is live no-heat stabilization, not a completed pilot.

### Hardware MM pilot complete; independently reviewed (29/10, 20:26 UTC+7)

Pilot finished 18:22:32 UTC+7 with five actual ST-Link trials, all preconditions
met, no TX drops or link recoveries, clean recorded heater/fan-off shutdown.
Independent raw review passed all five trials: G maxgap0.02 s, C maxgap1.32 s,
controller/FF/SP/params/PWM/temperature/voltage checks valid; root inspected
pilot_review/block_0_curves.png. Source and raw hashes still match.

Measured pilot RMS K: HAC candidate0.0805503, original HAC-delta-u0.1939922,
PI0.0777852, FC0.1141574, original HAC-u0.1579035. Candidate reduces RMS
58.48% from original HAC-delta-u but is 3.55% above PI. Candidate command TV
0.044221/min versus PI0.2403356/min; actual PWM TV24 versus PI121.2 count/min.
Candidate overshoot0.375 K and ready81.88 s; PI0.25 K and21.4 s. Thus smoother
actuation and better than original HAC, but not uniformly superior to PI.
One block only: no confidence interval, repeatability or population claim.
No ambient thermometer; measured voltage drift across randomized run order.

Fresh no-heat smoke data/stlink_20261029_202535 after verifying no debug
owner: matching flash, IMU32.375 C, VCC_IN23.677 V, MODE IDLE/PWM0, fault0.
Recorded pilot shutdown is historical; this smoke provides fresh off evidence.
Root review accepted entry to the frozen five-block20-trial independent
validation, without parameter/firmware/plan changes. Launched supervisor
11584; see alidation_launch.json. Preserved pilot_complete_state.json,
all pilot raw data and logs. Goal is not complete; validation still required.

### Validation status and transport incident (29/10, 21:28 UTC+7)

Validation live: one PI trial recorded ok with precondition true; runner is
in passive cooldown before trial2 HAC-u. Both supervisor/runner and their
OpenOCD owner verified by fresh command lines. Idle-rest stage had repeated
SWD read_memory parsing/restart errors, recovered before its clean final off.
First PI trial reported two read_memory parsing errors, longest poll gap2.17 s,
zero TX drops and zero transport restarts during run_plan. Recorded CSV
max gaps: G=1.54 s, C=2.6 s. Status ok alone is not full qualification;
preserve raw logs for final audit without changing frozen plans mid-session.
Fresh passive decode of existing OpenOCD response log confirms current
telemetry (see status_check_20261029_2128.json); no second debug connection
opened. Firmware, parameters and criteria remain unchanged.

### Validation stopped after a disqualifying sample gap (29/10, 21:30 UTC+7)

PI C gap2.600 s lies inside control window313.96 to316.56 s; seq17572
to17574 misses one controller sample. It fails the frozen <=2 s gap criterion
and consecutive-sequence audit despite runner metadata status ok. No qualified
validation trial yet. Stop intent/result retained separately. Stopped exactly
the verified supervisor11584/runner17584/OpenOCD20500/conhost tree during
passive cooldown before trial2; twenty fresh decoded G rows all IDLE/PWM0/
FAN0/fault0 and IMU still above reference+tol. No second debug connection.

This forced host stop did not run the shutdown hook; no fake FINAL_OFF was
created. Fresh no-heat smoke then failed init with corrupted ST-Link identity
(V3J12S54, VID3033:332C), before flash verification or any RAM commands.
Official CubeProgrammer probe listing at21:31 reports DEV_USB_COMM_ERR and
no serial/firmware, preserved in P:/Prj_STM32/IMU_Heater/data/stlink_validation_recovery_20261029_213105.
No active runner/debug owner remains. No post-stop live heater-off readback
was possible; preceding off telemetry is historical. User requested to power
board down, unplug probe USB10 s, check SWD/GND, reconnect USB then24 V.
No controller/firmware/plan change. Five-trial pilot remains independently
reviewed and valid; failed validation attempt/raw data must be preserved.

### Physical reconnect and fresh validation retry (29/10, 21:40 UTC+7)

User confirmed powering down, reseating probe USB/SWD/GND and restoring24 V,
no fan. No other hardware owner was present. Fresh no-heat smoke recovered
in data/stlink_20261029_213935: matching frozen flash, valid sensor,
zero faults, MODE IDLE/PWM0 before/after. Supply measured about23.63 V,
IMU32.25 C; device tick reset is consistent with the requested power cycle.
This recovery does not establish a physical root cause or long-term reliability.

Fresh campaign P:/Prj_STM32/IMU_Heater/data/hac_MM_validation_retry_20261029_214033 starts
all20 validation trials anew. Pilot approval is explicitly imported from
the original reviewed five-trial actual session; no new pilot is claimed.
Twenty-five frozen campaign hashes and29 independent pilot-review hashes
matched before launch. Plans/protocol/params/firmware/transport source unchanged;
only campaign-local manifest paths rebased. Prior invalid PI data and full
failed-attempt logs retained and excluded from the new validation.

Supervisor19892 launched21:40:48 UTC+7, same operational stop-at
30/10 23:00 UTC+7. Sequence fresh no-heat check,1200 s flat rest, then frozen
five-block comparison. New validation completed0/20 at launch. No goal
completion or validated performance claim. See attempt_provenance.json.

### Completed-trial quality observer added (29/10, 21:46 UTC+7)

ench/watch_hac_quality.py reads completed trials only, reuses independent
check_rows for G/C coverage, sequence, controller/SP/FF, fan/fault, PWM and
limits; observes the original supervisor process by Windows handle to avoid
PID reuse. It opens no SWD/USB session and sends no board command. New
read-only observer is not a change to frozen transport, firmware or plans.
Code compiled and CLI checked. A one-scan regression on the actual rejected
previous PI data correctly returned failure for C time coverage/gaps invalid.
It does not classify an unfinished campaign as complete; final root review
and all twenty expected quality-passing trials remain required.

Watcher11260 is live; source hash and launch recorded. Current
validation owner19892 and rest child3904 verified alive with fresh telemetry;
zero completed trials and no recorded quality failures yet. Firmware/plan/
candidate source hashes remain unchanged. See live_quality.json and
live_status_snapshot.json. The goal remains active awaiting physical data.

### Consolidated read-only status polling (29/10, 22:16 UTC+7)

	mp/poll_hac_status.py consolidates fresh CIM command identity, Windows
process-handle liveness, live-quality results and saved telemetry without
opening any debug connection or sending commands. Passive decoding of the
existing OpenOCD log requires device timestamps to advance between two
separate file reads; fresh file mtime alone cannot certify fresh telemetry.
The current board observation and process checks succeeded. Rest is still
running because its measured thermal slopes remain above the frozen0.01 K/min
threshold; no comparison trial has started. No frozen source, firmware,
controller parameter or gate changed. This is observation tooling, not
evidence that controller performance has completed validation.

### Retry flat-rest gate passed (29/10, 22:31 UTC+7)

No-heat rest completed after about50 min. Recorded flat result: IMU33.345 C,
MCU33.29 C over last1200 s, followed by verified_off=true, no errors and
mode/duty/fan/fault0. Saved-history slopes independently recomputed in
rest_entry_audit.json; unchanged0.01 K/min threshold retained. One transient
SWD read error occurred much earlier during warm-up, not during control.
Current supervisor19892 entered validation runner21836 at2026-10-29T22:31:36.853118+07:00.
Runner is collecting its mandatory600 s initial idle reference; zero comparison
trials complete. Source/plan/candidate/firmware hashes all still match.
Pilot and failed validation remain separate; do not pool their samples with
this new independent validation. Ambient still lacks an independent thermometer.

### Initial reference accepted; independent validation session created (29/10, 22:42 UTC+7)

Session P:/Prj_STM32/IMU_Heater/data/hac_MM_validation_retry_20261029_214033/20261029_223148_E5_directSQM_validation is
explicitly fake=false, transport=stlink. Its entire plan matches the frozen
validation plan, hash879916279e45302f50c51517d3ac7e7f8004e1ebf3995ed0d8ed97c00616b98e;
ELF hash also matches. Reference stable=true over600 s, mean IMU33.3666 C,
MCU33.3024 C. Exactly5 fresh blocks x4 controllers,900 s each, fan0 and
thermal preconditions required. Pilot and failed prior validation are excluded.

At22:42 the log entered trial1 PI_original, still in no-heat preconditioning
(mode/duty/fan/fault0 from fresh advancing G responses). No completed
comparison yet, no new performance claim. Entry evidence saved in
validation_session_entry_audit.json; source/firmware/controller structure unchanged.

### First retry validation PI acquisition active (29/10, 22:46 UTC+7)

Actual saved C/G data now show control mode3, PI controller1, SP40000 mK,
FF0, fan0 and fault0. Early C prefix has consecutive sequences and maximum
interval<=1.32 s, below the unchanged2 s limit; see first_PI_prefix_audit.json.
This partial check does not qualify the full900 s trial or establish a performance
result. Fresh G at22:47 observed IMU40.125 C, VCC_IN23.574 V, PWM71/10000
and mode3. Thus heater is actively controlled; the prior idle/off observation
is historical. Poll helper now keeps volatile pointer fields synchronized with
the time-stamped live observation, including current_heater_off_verified=false.
No frozen plan, firmware, controller parameter or structure changed.

### First independent validation trial qualified (29/10, 23:01 UTC+7)

PI trial completed23:00:59.428735, statusok, precondition_met=true. Whole
900 s raw G/C coverage independently checked with the declared check_rows:
Gmaxgap0.02 s, Cmaxgap1.32 s, consecutive C sequences; correct PI/SP40 C/
FF0, fan0/fault0, PWM mapping and voltage/temperature limits. Runner
reported longest pollgap1.05 s, zero TX drops and zero link restarts.
Live observer also classified it quality_passed. Full raw hashes and checks
recorded in first_PI_complete_quality_audit.json. Count1/20 valid; no
controller comparison conclusion yet.

Current owner continues no-fan passive cooldown before HAC_u_original trial2.
Fresh advancing G at23:01:18 confirms MODEIDLE/PWM0/FAN0/fault0 and IMU36 C;
this is an idle interval, not final session shutdown. Remaining19 trials and
all declared final review/performance gates still required. No parameter,
controller structure, firmware, source plan or acceptance threshold changed.
