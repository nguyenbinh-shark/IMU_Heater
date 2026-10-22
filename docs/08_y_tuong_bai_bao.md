# 8. Ý tưởng bài báo và đánh giá khả năng công bố

Báo cáo ngắn, viết ngày 22/10/2026, khi mới có mô phỏng và các lần thử boost trên board; chưa
chạy E3, E4. Đánh giá tầm tạp chí là ý kiến chủ quan, cần xem lại sau khi có số liệu phần cứng.

## 1. Ý tưởng trong một câu

Bộ điều khiển đại số gia tử (HAC) cho máy sấy IMU trên một board điều khiển robot giá rẻ, nơi
cảm biến nhiệt chậm và thô (1,28 s, 0,125 K), pin sụt và gió thổi; so sánh công bằng với fuzzy
Mamdani, PI và code của hãng, trên board thật, kèm chi phí tính trên MCU.

Tiêu đề gợi ý: *Hedge-Algebra-Based Temperature Control of a MEMS IMU Heater on a Low-Cost
Robot Controller: A Fair Hardware Comparison with Fuzzy and PI Control*.

## 2. Khoảng trống

- Sấy IMU để giảm trôi gyro đã có (Din và cộng sự, *Sensors* 2023: BMI088 + màng sấy + PID;
  Xia và cộng sự, *Sensors* 2009: TEC + PID). Các bài này chỉ dùng PID, không so sánh bộ điều
  khiển, mất 50–900 s để ổn định, và dùng đóng gói riêng trong phòng thí nghiệm.
- Fuzzy-PID cho nhiệt độ MEMS có nhưng phần lớn là mô phỏng, không trên board robot.
- HAC cho điều khiển nhiệt mới chỉ thấy một nghiên cứu mô phỏng Simulink.
- Thực tế ngành dùng rất rộng (DJI RoboMaster Type C, PX4, Taproot) nhưng không có đánh giá
  định lượng nào được công bố.

Chi tiết và nguồn: tra cứu ngày 22/10 trong phiên làm việc. Cần một lượt tra có hệ thống
(IEEE Xplore, Scopus, CNKI) trước khi viết phần tổng quan.

## 3. Đóng góp dự kiến

1. **Thiết kế HAC cho cảm biến chậm và thô**: 7 nhãn ngữ nghĩa, tham số α_in và α_out tạo mặt
   điều khiển phi tuyến có diễn giải ngôn ngữ, bộ ước lượng tốc độ đổi nhiệt bằng hồi quy 4 mẫu.
2. **So sánh công bằng trên phần cứng**: cùng khung PI gia số, cùng bảng luật 7×7, cùng bộ tối
   ưu với cùng ngân sách (3050 lần đánh giá cho mỗi bộ), cùng hàm chi phí và cùng bù áp pin;
   mọi bộ khởi động từ u = 0, không boost, để chỉ so bộ điều khiển; tách kịch bản để tune và
   kịch bản để kiểm tra; thử độ bền Monte Carlo; trình bày đánh đổi khởi động/giữ nhiệt bằng mặt
   Pareto thay vì một con số chi phí.
3. **Chi phí tính trên STM32H7** đo bằng bộ đếm DWT: HAC so với Mamdani tính trọng tâm.
4. **Phần cho robot** (cần E4): cổng calib bias gyro phải chờ nhiệt độ đứng yên, không chỉ vào
   dải; định lượng yaw trôi theo bộ điều khiển và theo cổng.

Mô hình nhiệt chỉ là công cụ để tune: một tiểu mục, xem [docs/07](07_mo_hinh_nhiet_de_hieu.md).

## 4. Bằng chứng đã có và còn thiếu

| Nội dung | Trạng thái |
|---|---|
| Firmware có PI, Fuzzy, HAC, Vendor bằng C, khớp bản Python | Có, đã kiểm thử |
| Mô hình nhiệt nhận dạng, kiểm chứng 93,6 % trên 5 phiên độc lập | Có (sơ bộ) |
| Khởi động nhanh trên board: trung vị 4,8 s tới mức giữ, 20 chu kỳ | Có (với PI) |
| Mô phỏng: so sánh 4 bộ, có/không FF, Monte Carlo, không boost, trễ đo 0,29 s | Có (23/10), kèm Pareto và biến thể hàm chi phí: [docs/09](09_bao_cao_dem_23_10.md) |
| **E3a, E3b: so sánh trên board ở 24 V và 21 V, lặp lại nhiều lần** | **Chưa có. Bắt buộc** |
| **Thời gian tính đo bằng DWT** | **Chưa có. Bắt buộc** |
| E3c: chạy trên MCU so với trên PC | Chưa có. Nên có |
| E4: bias gyro, yaw trôi theo cổng calib | Chưa có. Cần nếu muốn hướng tới Q1 |

## 5. Điểm mạnh và rủi ro

**Điểm mạnh**
- Phần cứng thật, board thương mại, mã nguồn và dữ liệu có thể công bố kèm.
- Quy trình so sánh công bằng chặt hơn đa số bài về fuzzy/HAC (cùng ngân sách tối ưu, tách tập
  tune/kiểm tra, Monte Carlo).
- Ứng dụng rõ: IMU sấy nhiệt dùng rất phổ biến trong robot thi đấu và drone.

**Rủi ro phản biện**
- **Đối tượng gần bậc nhất, PI đã đủ tốt.** Câu hỏi đầu tiên sẽ là "vì sao cần HAC?". HAC phải
  thắng rõ ở giữ nhiệt (dao động, giật PWM) hoặc chống nhiễu, có kiểm định thống kê. Lịch sử mô
  phỏng (chi tiết ở [docs/09](09_bao_cao_dem_23_10.md)):
  - Có boost: chi phí bị vọt lố của boost lấn át, mọi bộ gần như hòa.
  - Không boost, hàm chi phí gốc: HAC/FC chi phí thấp hơn PI (0,23–0,24 so với 0,43), nhưng chủ
    yếu nhờ đứng ngay dưới 40 °C để né phạt "vọt lố" nhỏ hơn một bước đo, cảm biến không thấy.
  - Không boost, chỉ phạt vọt lố cảm biến thấy được: HAC/FC giữ nhiệt tốt hơn PI thật sự (RMS
    0,035 so với 0,052 K, PWM êm hơn 4–6 lần, bền qua 2 seed; yaw trôi sau calib thì không bền),
    nhưng sẵn sàng chậm gấp đôi (48–66 s so với 26 s), vì PI mờ dạng gia số tăng công suất chậm.
  Đổi hàm chi phí sau khi đã thấy kết quả phải được nêu rõ trong bài, kèm kết quả cả hai bản.
  Câu trả lời cho "vì sao cần HAC": PI một bộ gain tuyến tính không làm được cả khởi động (sai số
  15 K) lẫn giữ nhiệt (sai số dưới 0,125 K). Gain đủ cao để giữ nhiệt như HAC thì vọt lố 3 K
  khi không có boost. HAC làm được cả hai bằng một bộ điều khiển. Nhưng khi có boost lo phần
  khởi động, PI ngang hoặc hơn HAC, nên bài phải nói rõ phạm vi của kết luận.
- **Ưu thế tính nhẹ** chỉ đúng khi so với Mamdani tính trọng tâm; fuzzy Sugeno tương đương HAC.
  Phải ghi rõ trong bài.
- **HAC và FC ngang nhau về chất lượng điều khiển** trong mô phỏng: thứ tự giữa hai bộ đổi theo
  seed của bộ tối ưu (docs/09). Khác biệt HAC so với FC nên dựa vào thời gian tính trên MCU và
  khả năng diễn giải tham số, không dựa vào chỉ tiêu nhiệt.
- **Một board, một con chip**: cần lặp nhiều lần chạy và nêu rõ giới hạn.
- **Bù áp pin không mới** (PX4 đã làm cùng công thức): chỉ nhận phần đánh giá định lượng.
- Đóng góp lý thuyết của HAC ít (không có phân tích ổn định hay phương pháp thiết kế mới).

## 6. Đánh giá tầm tạp chí

| Kịch bản | Tầm thực tế | Ví dụ nơi nộp |
|---|---|---|
| Như hiện tại (mô phỏng + nhận dạng + thử boost) | Chưa nên nộp tạp chí; hội nghị được | Hội nghị IEEE trong khu vực, hội nghị trong nước |
| Thêm E3a, E3b có thống kê và DWT; HAC ngang hoặc hơn nhẹ | **Q2**, khả năng tốt | *Sensors* (MDPI, Q2, IF 3,5 theo JCR 2024), *IEEE Access* (Q2 theo JCR 2023) |
| Như trên, nhấn mạnh phần HAC và fuzzy | Q2 | *International Journal of Fuzzy Systems* (Q2 theo Scopus, IF 3,6) |
| Thêm E4 cho thấy lợi ích định vị đo được và HAC thắng có ý nghĩa thống kê | Q1 có thể, xác suất thấp đến trung bình | *IEEE Sensors Journal* (Q1), *Measurement* (Q1) |
| Tạp chí điều khiển Q1 (*Control Engineering Practice*, *ISA Transactions*) | Khó | Cần thêm đóng góp lý thuyết hoặc phương pháp thiết kế HAC mới |

Quartile thay đổi theo năm và theo nhóm ngành; kiểm tra lại trên JCR hoặc Scimago trước khi
chọn nơi nộp.

**Nhận định**: mục tiêu thực tế là **Q2**, cụ thể *Sensors* hoặc *IEEE Access*, khi đã có E3 trên
board. Nếu E4 ra kết quả tốt và HAC thắng rõ trên phần cứng thì thử *IEEE Sensors Journal*. Nếu
HAC không hơn PI trên board, bài vẫn có thể ở mức Q2–Q3 với hướng "so sánh công bằng, khi nào
HAC/fuzzy có ích cho cảm biến chậm", miễn là trung thực và có dữ liệu tốt.

## 7. Việc ưu tiên

1. Chọn hàm chi phí chính thức (gốc hay chỉ phạt phần cảm biến thấy được), chốt bộ tham số tune
   cho E3.
2. Nạp firmware 0.2.1, chạy thử ngắn, rồi chạy E3a và E3b (qua đêm), đo DWT. Không có USB-UART
   thì dùng `run_plan.py --stlink`.
3. Quyết định có làm E4 hay không, dựa trên kết quả E3.
4. Tra cứu tài liệu có hệ thống, rồi viết bản thảo theo khung IEEE như bài tay máy.
