# Báo cáo tiến độ điều tra và hiệu chỉnh HAC trên IMU Heater

**Chốt trạng thái: 06:19 ngày 31/10/2026, UTC+7.**

Mục tiêu là cải thiện HAC trên phần cứng để đạt xu hướng tốt như mô phỏng khi so với PI và FC, chỉ thay các tham số SQM có ý nghĩa lý thuyết, giữ nguyên cấu trúc bộ điều khiển. Báo cáo này tổng hợp kết quả hiện hành; [nhật ký phát triển trước đó](12_HAC_parameter_revision.md) được giữ để truy vết lịch sử.

## 1. Kết quả chính và trạng thái hiện tại

**Đã cải thiện HAC rõ so với HAC gốc và giảm mạnh biến thiên lệnh, nhưng chưa đạt mục tiêu RMS không kém PI.** Điểm tiến bộ mới nhất là có một mô hình dự báo bổ sung vượt qua phép đo kiểm tra mới, đủ điều kiện dùng cho bước tối ưu trên PC.

| Hạng mục | Đã làm được | Trạng thái/kết luận |
|---|---|---|
| Bộ HAC MM đã thử trước đó | Đánh giá năm khối, mỗi khối bốn bộ điều khiển; gồm 19 lượt gốc hợp lệ và một lượt PI lặp kỹ thuật | RMS HAC cao hơn PI 7,76%; chưa đạt mục tiêu |
| Bộ HAC thử ngày 30/10 | Hoàn tất pilot năm bộ điều khiển, cả năm lượt đạt kiểm tra chất lượng dữ liệu | Giảm TV lệnh 88,20% so với PI, nhưng RMS cao hơn PI 21,89%; không chuyển bộ này sang 20 lượt kiểm chứng |
| Kiểm tra mô hình mới nhất | Hoàn tất một bài bốn bậc công suất, 2.460 s, dữ liệu liên tục | Hai mô hình cũ trượt; mô hình bổ sung đạt RMSE 0,11297 °C |
| Thu dữ liệu STM32 | Đã nạp bản firmware tăng bộ đệm truyền 4 KiB lên 64 KiB, giữ nguyên mã điều khiển | Lượt mô hình mới không mất số thứ tự C, không có TX drop |
| Tối ưu HAC tiếp theo | Đã chuẩn bị tìm kiếm chín tham số, kiểm tra số học C/Python, training và holdout riêng | Kiểm tra sẵn sàng đạt; **chưa khởi chạy vòng tối ưu này** |
| Pilot và 20 lượt cho ứng viên tương lai | Đã chuẩn bị công cụ và tiêu chí | **Chưa có ứng viên mới được duyệt; chưa chạy các lượt này** |

Tại 06:19, kiểm tra tiến trình không thấy tác vụ thí nghiệm, OpenOCD hay bộ tối ưu HAC đang chạy. Bộ nhớ khả dụng khoảng 2,58 GiB RAM và 42,82 GiB hạn mức cam kết, đã vượt điều kiện bộ nhớ của trình khởi chạy. Dung lượng trống: C khoảng 140,44 GiB, P khoảng 17,19 GiB. Lần khởi chạy trước từng bị chặn vì thiếu bộ nhớ; không có tiến trình tối ưu con được tạo ở lần đó. Xem [ảnh chụp trạng thái máy](reports/20261031_hac/runtime_snapshot.json).

**Lần đọc phần cứng gần nhất được lưu là 04:05:44 ngày 31/10:** nguồn 24,064–24,075 V, IMU 30,0–30,125 °C, MCU khoảng 30,405 °C; MODE/PWM/quạt/fault đều bằng 0. Đây là xác nhận tại thời điểm đo, không phải phép đo trực tiếp lúc 06:19. Việc lập báo cáo không mở thêm phiên ST-Link. Xem [bản ghi nguồn và tắt sấy](reports/20261031_hac/evidence/latest_recorded_off_check.json).

## 2. Cách đọc các chỉ tiêu

- **RMS điều khiển:** căn trung bình bình phương sai số số đọc BMI088 so với điểm đặt 40 °C, trên 300 s cuối mỗi lượt 900 s. Đây là tiêu chí chính để so HAC với PI/FC.
- **RMSE mô hình:** sai số giữa đường nhiệt mô hình dự báo và số đọc BMI088 trong bài công suất đặt trước. Chỉ tiêu này đánh giá mô hình dự báo, không phải chất lượng bộ điều khiển.
- **TV lệnh/phút:** tổng trị tuyệt đối các thay đổi lệnh chuẩn hóa, chia cho thời gian tính theo phút. Giá trị thấp thể hiện lệnh ít biến thiên. TV thấp không tự chứng minh tiêu thụ năng lượng thấp.
- **TV PWM thực:** tính tương tự từ số đếm PWM áp dụng trên board, giúp kiểm tra lợi ích còn tồn tại sau lượng tử PWM.
- **Thời gian sẵn sàng:** thời điểm có mười số đọc liên tiếp trong ±0,5 °C quanh điểm đặt, đồng thời độ trải của mười số đọc không quá 0,125 °C. Chỉ tiêu này khác thời gian xác lập.

Độ tăng 1 K bằng độ tăng 1 °C; báo cáo dùng °C cho sai số nhiệt. Không dùng nhiệt độ liên tục bên trong mô phỏng để thay cho RMS số đọc khi xét đạt trên phần cứng.

## 3. Kết quả thí nghiệm bộ HAC MM trước đó

Đã có bộ dữ liệu so sánh năm khối. Nguồn gồm **19 lượt gốc đạt chất lượng và một lượt PI chạy lặp kỹ thuật**; lượt PI gốc có khoảng trống C 3,84 s và thiếu hai mẫu nên bị loại. Dữ liệu gốc và nguồn gốc lượt thay thế được bảo toàn. Vì vậy, không mô tả đây là 20 lượt đều đạt ngay lần đầu.

| Bộ điều khiển | RMS trung bình (°C) | TV lệnh/phút | TV PWM (count/phút) | Sẵn sàng trung bình (s) |
|---|---:|---:|---:|---:|
| HAC-Δu MM | 0,072882 | 0,040818 | 21,04 | 69,34 |
| PI gốc | 0,067632 | 0,215844 | 108,56 | 21,75 |
| FC gốc | 0,099656 | 0,238600 | 120,00 | 51,00 |
| HAC-u gốc | 0,201251 | 1,261289 | 632,80 | 44,40 |

HAC MM có RMS cao hơn PI **7,76%**, trong khi TV PWM thấp hơn **80,62%**. Cả năm lượt HAC có vọt lố 0,375 °C và 100% số đọc của 300 s cuối nằm trong ±0,5 °C. Tuy vậy, bộ này vẫn trượt điều kiện RMS không cao hơn PI.

Chênh RMS ghép cặp HAC trừ PI trung bình là **+0,005249 °C**, khoảng t 95% mô tả **[−0,002905; +0,013403] °C**, với năm cặp. Khoảng chứa 0 chưa xác lập ưu thế và không làm điều kiện trung bình đã chốt trở thành đạt. Bỏ khối có PI chạy bù hoặc chỉ xét ba khối đầu vẫn cho RMS HAC cao hơn PI.

Giới hạn của dữ liệu: một lượt PI lặp ngoài vị trí xáo thứ tự ban đầu, có ngắt kết nối/lấy lại mốc nghỉ ở khối 3; hai khối đầu dùng nguồn người dùng báo là pin, các lượt sau khoảng 24,08 V. Các điều kiện này phải đi cùng khi công bố kết quả.

Bằng chứng: [kết quả năm khối và độ bất định](reports/20261031_hac/evidence/mm_5block_review.json), [quyết định sau xem đường dữ liệu](reports/20261031_hac/evidence/mm_5block_root_review.json).

## 4. Pilot HAC gần nhất: tốt hơn HAC gốc, vẫn chưa bằng PI về RMS

Pilot ngày 30/10 gồm năm lượt thật, mỗi bộ một lượt, thời lượng 900 s/lượt. Cả năm lượt đạt kiểm tra chất lượng. Một sự kiện đọc SWD được phục hồi và lưu lại; không gây mất số thứ tự C trong pilot này. Không gọi đây là phiên hoàn toàn không có lỗi liên lạc.

| Bộ điều khiển | RMS 300 s cuối (°C) | TV lệnh/phút | Vọt lố (°C) | Sẵn sàng (s) |
|---|---:|---:|---:|---:|
| HAC ứng viên | 0,083156 | 0,024179 | 0,375 | 82,94 |
| HAC-Δu gốc, cùng cấu trúc | 0,154067 | 0,464556 | 0,375 | 137,50 |
| PI gốc | 0,068222 | 0,204990 | 0,125 | 20,16 |
| FC gốc | 0,103464 | 0,253175 | 0,375 | 47,04 |
| HAC-u gốc, dạng vị trí | 0,153635 | 1,277476 | 1,375 | 44,54 |

Ứng viên giảm RMS khoảng **46,0% so với HAC-Δu gốc** và **19,6% so với FC**, đồng thời giảm TV lệnh **88,20% so với PI**. Nhưng RMS cao hơn PI **21,89%** và thời gian sẵn sàng dài hơn. Tỷ lệ số đọc trong ±0,5 °C ở 300 s cuối của ứng viên là 100%.

**Quyết định:** không đưa ứng viên này sang chiến dịch 20 lượt mới vì trượt tiêu chí RMS. Đây chỉ là một khối pilot, chưa cho phép kết luận ưu thế thống kê hay so sánh ứng viên này với bộ MM qua hai chiến dịch như thể điều kiện giống hệt nhau.

Chín tham số thực truyền xuống của ứng viên pilot, theo thứ tự `[a_e, rho_ne, rho_pe, a_d, rho_nd, rho_pd, a_u, rho_nu, rho_pu]`:

```text
[0.840444, 0.925817, 0.187119,
 0.227447, 0.759087, 0.813988,
 0.050223, 0.039578, 0.952439]
```

![Pilot thực năm bộ điều khiển: đường nhiệt và PWM](reports/20261031_hac/pilot_5_controllers.png)

Bằng chứng: [bảng chỉ tiêu từng lượt](reports/20261031_hac/evidence/pilot_metrics.csv), [kiểm tra chất lượng, đường dữ liệu và quyết định không chạy validation](reports/20261031_hac/evidence/pilot_root_review.json).

## 5. Điều tra nguyên nhân khác biệt mô phỏng – thực tế

### 5.1. Chưa phát hiện sai lệch lớn trong phép tính điều khiển được kiểm tra

Phát lại 706 cập nhật của HAC ứng viên bằng cùng chuỗi số đọc đã ghi, không cần mô hình nhiệt: sai khác lệnh chuẩn hóa tối đa khoảng **7,16 × 10⁻⁶ với mã C** và **7,64 × 10⁻⁶ với Python**, đều dưới ngưỡng kiểm tra phần mềm 2 × 10⁻⁴. Tham số sáu chữ số khớp metadata.

Kết quả này làm giảm khả năng lỗi tính toán/truyền tham số lớn giải thích pilot, nhưng không chứng minh toàn bộ firmware hoàn toàn không có lỗi. Bằng chứng: [đối chiếu lệnh với dữ liệu thực](reports/20261031_hac/evidence/candidate_command_replay.json).

### 5.2. Cách chấm mô phỏng ban đầu và phần cứng khác nhau

[Bản thảo paper v2 hiện có](../paper_v2/main.tex) mô tả RMS **nhiệt độ thật bên trong mô phỏng**: HAC khoảng 40,6 mK, FC 46,1 mK, PI 53,5 mK trong tập Monte Carlo 210 ca. RMS thực trong báo cáo này lấy trực tiếp từ số đọc BMI088 lượng tử 0,125 °C. Hai loại RMS này không phải cùng một đại lượng để đối chiếu trực tiếp từng con số.

Vì vậy, thứ hạng tốt trong mô phỏng ban đầu chưa bảo đảm thứ hạng RMS số đọc trên phần cứng. Bước tối ưu mới đã chuẩn bị đánh giá trên **số đọc mô phỏng có lượng tử/nhiễu**, đồng thời giữ nhiệt độ liên tục làm chẩn đoán phụ.

### 5.3. Sai khác nhịp gọi điều khiển đã được kiểm tra, chưa giải thích được mức chênh

Nhịp cập nhật thực trong pilot khoảng 1,16–1,32 s, trung bình khoảng 1,276 s, theo cơ chế sự kiện cảm biến và timeout của firmware. Phép đối chiếu 2.016 mô phỏng có cặp điều kiện giống nhau cho thấy thay nhịp đều bằng cơ chế thực chỉ làm RMS ứng viên thay đổi khoảng **−0,9% đến +1,0%** trên các trung bình đã xét. Mức này chưa giải thích chênh 21,89% so với PI ở pilot thực.

Đây là phân tích độ nhạy trên hai mô hình cũ, không phải phép chứng minh mô hình nhiệt đúng. Không có cơ sở từ kiểm tra này để thay chu kỳ danh định hoặc sửa cấu trúc. Xem [kết luận đối chiếu nhịp](reports/20261031_hac/evidence/event_timing_conclusion.md).

### 5.4. Phần RMS thua PI chủ yếu là biến thiên số đọc

Từ 235 mẫu ở 300 s cuối mỗi lượt ứng viên và PI: chênh MSE là **0,00226064 °C²**; khoảng **97,75%** chênh lệch đến từ phương sai số đọc, khoảng **2,25%** từ bình phương độ lệch trung bình. Vì thế chỉ bù một offset cố định khó giải quyết phần lớn chênh lệch quan sát được.

Độ nhạy cục bộ của bề mặt SQM ứng viên cũng thấp hơn các thang tăng lệnh tương ứng của PI: tỷ số trung bình nhân khoảng 0,271 ở nhánh sai số và 0,0768 ở nhánh tốc độ sai số. Đây là gợi ý để khảo sát hình học tham số. HAC và PI không tương đương vì khác cách dùng sai số trước/hiện tại, ước lượng LS4 và các miền bất đối xứng.

**Chưa tách được** phần phương sai do nhiệt thật, nhiễu cảm biến và lượng tử; chưa chứng minh độ nhạy thấp là nguyên nhân nhân quả làm RMS thua PI. Người dùng không có đầu đo nhiệt độc lập.

![Phân rã sai số số đọc và độ nhạy cục bộ, phân tích lại pilot cũ](reports/20261031_hac/pilot_error_decomposition.png)

Bằng chứng: [phân rã phương sai và độ nhạy SQM](reports/20261031_hac/evidence/pilot_variance_audit.json).

## 6. Kết quả mới về mô hình và chất lượng thu dữ liệu

### 6.1. Một lượt kiểm tra mô hình mới đã đạt chất lượng

Lượt mới hoàn tất tối 30/10, sau nghỉ nền phẳng 1.200 s và đo tham chiếu 600 s. Bài thử gồm 60 s không sấy rồi bốn bậc duty **0,0065 → 0,0080 → 0,0050 → 0,0090**, mỗi bậc 600 s; tổng 2.460 s. Sấy tắt lúc khoảng 23:10.

- Khoảng cách mẫu G lớn nhất: **0,020 s**; mẫu C: **1,32 s**; C liên tiếp, không mất số thứ tự.
- Lệnh duty thực được kiểm tra, quạt và fault đều 0.
- Có 1.931 số đọc C trong tập chấm; không phải 1.931 lần lặp độc lập.
- Log đo không có TX drop hay khởi động lại liên kết; khoảng chờ poll lớn nhất 0,70 s.
- Hai attempt trước bị lỗi liên tục dữ liệu vẫn được giữ riêng và không dùng làm phép kiểm chứng mô hình đạt.

Xem [chất lượng lượt đo](reports/20261031_hac/evidence/fresh_model_data_quality.json).

### 6.2. Hai mô hình cũ trượt, mô hình bổ sung đạt

Các mô hình được giữ cố định trước khi chạy lượt kiểm tra mới. Cùng dùng mốc trước sấy 33,62143 °C, offset trạng thái board ban đầu bằng 0; không fit lại tham số theo phần dữ liệu sau bật sấy của lượt kiểm tra.

| Mô hình | RMSE toàn phần có sấy (°C) | Sai số trung bình dự báo trừ đo (°C) | Ngưỡng 0,25 °C |
|---|---:|---:|---|
| Mô hình cũ 0 | 0,27903 | +0,17472 | Không đạt |
| Mô hình cũ 1 | 0,33566 | −0,31256 | Không đạt |
| Mô hình bổ sung đăng ký riêng trước lượt đo | **0,11297** | −0,05950 | **Đạt để phát triển trên PC** |

Mô hình bổ sung giảm RMSE khoảng **59,5% so với mô hình 0** và **66,3% so với mô hình 1** trên cùng lượt đo mới. RMSE bốn đoạn lần lượt **0,08210; 0,07264; 0,13227; 0,14640 °C**. Hai đoạn cuối còn dự báo thấp trung bình khoảng 0,11–0,13 °C.

Mô hình bổ sung được fit từ đoạn 1.860 s đạt chất lượng của dữ liệu phát triển trước đó, rồi đăng ký cho phép thử mới lúc 21:53:52, trước khi bật duty đầu tiên lúc 22:30:09. Kết quả này được ghi riêng; **không đổi hai kết quả trượt của mô hình chính thành đạt**. Đã xem đường dự báo và đưa đúng mô hình bổ sung vào danh sách dùng để tối ưu trên PC.

![Mô hình bổ sung dự báo lượt phần cứng mới bằng tham số đã cố định](reports/20261031_hac/additional_model_fresh_prediction.png)

Giới hạn: chỉ mới có một bài kiểm tra mới ở điều kiện board đã ổn định, không quạt, nguồn khoảng 24 V; tham số `r_ha` chạm biên số học khi fit, nên các R/C là tọa độ dự báo, chưa phải các hằng số vật lý đã đo riêng. Mốc nhiệt nghỉ tương đương không phải phép đo nhiệt độ phòng. Chưa xác nhận mô hình cho khởi động lạnh, gió cưỡng bức hoặc các điều kiện nguồn khác.

Bằng chứng: [hai mô hình cũ](reports/20261031_hac/evidence/frozen_model_results.json), [kiểm tra mô hình bổ sung](reports/20261031_hac/evidence/additional_model_review.json), [danh sách mô hình được phép dùng](reports/20261031_hac/evidence/qualified_predictor_registry.json).

### 6.3. Đã cải thiện khả năng giữ dữ liệu khi máy tính đọc chậm

Đã build riêng và nạp firmware ngày 30/10 lúc 21:52, chỉ thay `TX_SIZE` trong `link.c` từ 4.096 thành 65.536 byte. `controllers.o` và toàn bộ object khác giữ nguyên; chỉ `link.o` thay đổi. Firmware ELF đang dùng có SHA-256:

```text
1632678fd20ab14b0bcdba40811bf385f0219f5da7a4562babaca719c4fc1e13
```

Đã kiểm tra phần mềm với các tình huống host ngừng đọc hữu hạn, và lượt đo thật sau đó giữ liên tục dữ liệu. Đây là cải tiến đường thu dữ liệu, chưa chứng minh nguyên nhân vật lý mọi lỗi USB/SWD trước đây và không phải một thay đổi thuật toán HAC. Bản nguồn/ELF gốc trong workspace vẫn được giữ cho truy vết. Công cụ đọc tiếp theo cần dùng đúng cấu hình bộ đệm 64 KiB và ELF tương ứng.

Bằng chứng: [kiểm tra bản build](reports/20261031_hac/evidence/firmware_build_qualification.json), [bản ghi nạp và xác minh](reports/20261031_hac/evidence/firmware_flash_report.json).

## 7. Những điểm mới có thể đưa vào báo cáo nghiên cứu

| Điểm mới | Bằng chứng hiện có | Phạm vi kết luận |
|---|---|---|
| Chỉ hiệu chỉnh tham số SQM đã giảm mạnh biến thiên lệnh/PWM so với HAC gốc và PI | Pilot thật; bộ MM năm khối | Có đánh đổi độ chính xác và tốc độ sẵn sàng; chưa chứng minh HAC tốt hơn PI tổng thể |
| Phát hiện cần so cùng RMS số đọc khi chuyển từ mô phỏng sang phần cứng | Đối chiếu định nghĩa metric và log | Cải thiện phương pháp đánh giá; chưa phải kết quả thắng mới |
| Mô hình bổ sung dự báo được một bài nhiều bậc mới với RMSE khoảng 0,113 °C | Tham số cố định trước phép đo, dữ liệu liên tục, không fit lại sau sấy | Bằng chứng dự báo ở miền thử đã đo; chưa xác nhận mọi điều kiện |
| Điều tra có thể kiểm tra lại: phát lại lệnh, nhịp gọi thực, phương sai và hình học SQM | Các báo cáo nguồn/hash đi kèm | Thu hẹp giả thuyết; chưa xác lập một nguyên nhân duy nhất |
| Tăng độ tin cậy đường thu dữ liệu mà giữ nguyên mã bộ điều khiển | Kiểm tra object, thử phần mềm, một lượt thật đạt chất lượng | Thành quả triển khai/thí nghiệm; không tự tạo ưu thế thuật toán |
| Chuẩn bị tìm kiếm hình học SQM rộng hơn, có chặn mất thứ tự nút trong float | 4.019 vector kiểm tra: 3.997 nhận, 22 loại | Kết quả phần mềm; chưa có ứng viên hay hiệu năng vòng kín mới |

Các điểm này là đóng góp trong dự án và bằng chứng bổ sung. Báo cáo chưa thực hiện rà soát tài liệu để khẳng định tính mới so với toàn bộ nghiên cứu đã công bố.

## 8. Phạm vi tìm tham số tiếp theo đã chuẩn bị

Chỉ thay chín tọa độ SQM của `HACpurePI4H`/CTRL 10. Giữ 11 nhãn, bảng luật, miền vật lý và điểm trung hòa, nội suy, LS4, tích lũy/clamp, chu kỳ danh định 1,28 s, PWM và các tham số PI/FC/HAC-u. Không thêm bộ lọc, deadband, gain, FF hay BOOST.

Khoảng tìm kiếm PC mới là **[0,0025; 0,9975] cho cả chín tọa độ**, nằm trong miền mở (0,1) được nêu trong biểu diễn tham số của bản thảo. Khoảng này thay phạm vi tìm kiếm cũ [0,02; 0,98] cho vòng phát triển sắp tới, không sửa các bộ số hay kết quả đã đóng băng. Mỗi bộ số làm tròn sáu chữ số còn phải được mã C kiểm tra độ đo dương, tổng đúng trong dung sai, các nút nằm trong miền và tăng nghiêm ngặt với khoảng cách tối thiểu 10⁻⁶. Nằm trong hộp tìm kiếm không tự động có nghĩa là hợp lệ.

Pipeline đã chuẩn bị 24 ca training cho mỗi giai đoạn và 96 ca holdout độc lập cho mỗi mô hình đủ điều kiện; hiện danh sách có **một mô hình bổ sung**. Có thay đổi tham số plant, nhiễu/tương quan, trễ, điện áp và trạng thái nhiệt trong miền khảo sát. Đánh giá đúng bộ số sáu chữ số trong fitness; cố định ứng viên sau training, kiểm tra C/Python trước khi mở holdout. Tiếp đó xem đường dữ liệu mô phỏng và kiểm tra tiêu chí, rồi mới xét pilot thật.

**Chưa có kết quả của vòng tìm kiếm này.** Kiểm tra `--check-ready` mới nhất trả về `ready=true`; đó chỉ là xác nhận đầu vào đủ điều kiện. Bằng chứng: [cấu hình pipeline](reports/20261031_hac/evidence/wide_SQM_pipeline.json), [kiểm tra miền SQM trên PC](reports/20261031_hac/evidence/wide_SQM_software_qualification.json).

## 9. Công việc cần làm sắp tới

| Ưu tiên | Công việc | Điều kiện kết thúc/đầu ra |
|---|---|---|
| 1 | Kiểm tra lại nguồn và trạng thái không sấy bằng đúng công cụ 64 KiB; đo nghỉ phẳng sau khi cấp lại 24 V | Số đọc mới: sấy/quạt tắt, nguồn đạt; cả IMU/MCU có độ dốc không quá 0,01 °C/phút trên 1.200 s, kèm tham chiếu nghỉ 600 s |
| 2 | Kiểm tra miền nhiệt nghỉ hiện tại so với mô hình và thiết kế ca tối ưu | Mốc cũ khoảng 33,62 °C, trong khi lần đọc 04:05 chỉ khoảng 30 °C; chưa biết mốc ổn định mới. Thiết kế PC hiện chỉ khảo sát mốc cũ ±0,15 °C. Phải giải quyết độ phủ này trước khi chấp nhận ứng viên cho điều kiện mới |
| 3 | Chạy tối ưu PC trên mô hình đủ điều kiện, chỉ chín tham số | Log, nguồn/hash, bộ số sáu chữ số cố định, kết quả training; không nạp ứng viên chỉ vì cost thấp |
| 4 | Kiểm tra số học, holdout độc lập và các đường nhiệt/lệnh | C/Python đạt sai khác lệnh tối đa 2 × 10⁻⁴; RMS trung bình không quá 0,99 lần đối chứng PI/FC tốt nhất, TV không quá 0,75 lần đối chứng tốt nhất; mỗi ca vọt lố ≤0,75 °C và sẵn sàng trước 900 s |
| 5 | Chạy pilot mới năm bộ: HAC mới, PI, FC, HAC-u, HAC-Δu gốc | Năm lượt chất lượng hợp lệ; HAC RMS không cao hơn cả PI/FC, TV ≤0,8 lần đối chứng tốt nhất, vọt lố ≤0,75 °C, sẵn sàng <900 s, tỷ lệ trong ±0,5 °C ở 300 s cuối ≥99,5%; xem dữ liệu gốc và xác nhận tắt sấy |
| 6 | Nếu pilot đạt, chạy **năm khối mới × bốn bộ = 20 lượt mới** | Giữ nguyên ứng viên đã chốt; thứ tự xáo trong khối; điều kiện nguồn/nhiệt hợp lệ; không gộp pilot hay chiến dịch cũ |
| 7 | Phân tích đủ 20 lượt và quyết định đạt/chưa đạt | RMS HAC trung bình ≤cả PI/FC; TV thấp hơn cả hai; mọi lượt HAC vọt lố ≤1 °C và tỷ lệ trong vùng ≥99,5%; báo cáo từng khối, chênh ghép cặp/độ bất định, đường dữ liệu và tắt sấy mới |
| 8 | Đồng bộ báo cáo nghiên cứu và paper v2 theo bằng chứng thực | Tách rõ so sánh tham số gốc với nghiên cứu hiệu chỉnh HAC; giữ dữ liệu không đạt và các giới hạn, không thay bảng mô phỏng cũ bằng tập mới không cùng nguồn gốc |

Nếu mốc nhiệt nghỉ mới nằm ngoài miền đã kiểm tra, cần thêm phép kiểm tra dự báo hoặc xây dựng lại thiết kế phát triển **trước** khi xem kết quả giữ lại để kiểm chứng. Không đơn giản gán mốc phòng bằng 26 °C hay chấp nhận mô hình cũ cho mọi nền nhiệt. Nếu tham số ứng viên thay đổi sau khi xem holdout/pilot, phải coi đó là vòng phát triển mới và cần kiểm chứng mới.

Riêng thời gian ghi dữ liệu: pilot năm lượt cần **75 phút** và validation 20 lượt cần **5 giờ**, tổng **6 giờ 15 phút**. Chưa tính nghỉ nền, làm nguội giữa lượt, tối ưu, kiểm tra mô hình và xử lý sự cố; vì vậy chưa thể hẹn giờ hoàn tất toàn bộ từ các con số này.

## 10. Những việc chưa được phép kết luận từ dữ liệu hiện có

- Chưa đạt mục tiêu HAC có RMS không kém PI đồng thời lệnh ít biến thiên hơn cả PI/FC.
- Chưa chứng minh sự ổn định nhiệt thật dưới bước lượng tử 0,125 °C; không có đầu đo nhiệt độc lập. RMS số đọc nhỏ hơn 0,125 °C vẫn có thể xảy ra do nhiều mẫu đúng điểm đặt.
- Phòng 26 °C là điều kiện người dùng báo, chưa có nhiệt kế đo độc lập; không dùng như chuỗi nhiệt môi trường đã đo.
- Chưa chứng minh một nguyên nhân duy nhất của khoảng cách mô phỏng – thực; hiện có sai lệch mô hình và cách đo/chấm, còn cơ chế gây phương sai cần kiểm tra tiếp.
- TV thấp không tự chứng minh giảm năng lượng, tăng tuổi thọ hoặc cải thiện độ lệch gyro/yaw. Các kết luận quán tính cần thí nghiệm riêng.
- Chưa có kết quả phần cứng mới cho ứng viên của pipeline rộng; mô hình đạt không đồng nghĩa bộ điều khiển đạt.

## 11. Cách sử dụng kết quả cho paper v2

Bản thảo hiện vẫn có đoạn trình bày snapshot tạm thời ba khối và ngân sách tuning gốc 3.050 đánh giá cho mỗi bộ. Khi sửa bài cần xác định lại đúng tập dữ liệu dùng cho từng bảng và sửa nhất quán số khối, giới hạn, hình và kết luận.

Có thể viết ở thời điểm này: **hiệu chỉnh tham số HAC giảm mạnh biến thiên cơ cấu chấp hành, nhưng dữ liệu thực hiện có chưa cho thấy RMS tốt hơn PI; mô hình dự báo bổ sung đã vượt qua một phép đo kiểm tra mới và đang được dùng để chuẩn bị hiệu chỉnh tiếp.**

Chưa thể viết HAC mới thắng PI về RMS hoặc đã hoàn tất kiểm chứng trên 20 lượt mới. HAC đã nhận thêm ngân sách phát triển, nên không dùng bộ HAC hiệu chỉnh để tái khẳng định phép so sánh ngân sách tối ưu bằng nhau với các baseline gốc. Báo cáo này không chỉnh nội dung hay thay dữ liệu của paper v2.

## 12. Hồ sơ bằng chứng đi kèm

Các bảng trong báo cáo được đối chiếu từ JSON/CSV kết quả đã lưu. Thư mục [hồ sơ báo cáo](reports/20261031_hac/) chứa ba hình gốc được sao chép nguyên byte, 16 tệp bằng chứng và ảnh chụp trạng thái PC. [Manifest](reports/20261031_hac/evidence_manifest.json) ghi đường dẫn nguồn, đường dẫn bản sao và SHA-256 để kiểm tra lại.

Thư mục dữ liệu thí nghiệm gốc: `C:\Users\shark\IMU_Heater_runs`. Các lượt lỗi và dữ liệu bị loại vẫn được giữ. Tệp báo cáo và bản sao bằng chứng không thay đổi tham số điều khiển, nguồn firmware hay các kết quả đã đóng băng.
