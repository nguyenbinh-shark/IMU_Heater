# 7. Mô hình nhiệt, giải thích cho người không chuyên

Tài liệu này dành cho người viết bài về bộ điều khiển (HAC) nhưng không làm về truyền nhiệt.
Mục tiêu: hiểu đủ để viết một tiểu mục "mô hình đối tượng dùng để chỉnh bộ điều khiển" và trả
lời được các câu hỏi phản biện cơ bản. Chi tiết kỹ thuật nằm trong
[báo cáo nhận dạng](../data/identified/20261022_231653/report.md).

## Mô hình dùng để làm gì

Bộ điều khiển (PI, Fuzzy, HAC) được chỉnh tham số bằng tối ưu trên máy tính, trên hàng nghìn lần
mô phỏng. Muốn vậy cần một mô hình cho biết: cấp bao nhiêu công suất sấy thì nhiệt độ IMU thay đổi
thế nào, nhanh hay chậm. Mô hình chỉ là **công cụ để chỉnh**. Kết luận về bộ điều khiển trong bài
đến từ thí nghiệm trên board thật (E3), không phải từ mô hình.

## Hình dung bằng bình nước

Hãy coi mỗi khối vật liệu là một bình chứa nhiệt, nối với nhau bằng ống dẫn nhiệt:

```
 công suất sấy P ──> [ đảo IMU (h) ] ──ống R_hi──> [ chip BMI088 (i) ]  <- cảm biến đo ở đây
                         │       │
                    ống R_ha   ống R_hb (cầu nối 3 mm)
                         │       │
                    không khí  [ phần còn lại của board (b) ] <── tự nóng P_self (MCU, DC-DC)
                                  │
                             ống R_ba
                                  │
                             không khí
```

- **Bình to (nhiệt dung C lớn)** thì nóng lên chậm. Đảo IMU nhỏ (5 × 7 × 2 mm) nên C nhỏ, nóng
  nhanh. Board lớn nên nóng chậm.
- **Ống nhỏ (nhiệt trở R lớn)** thì nhiệt đi qua ít. Đường cắt quanh đảo làm ống từ đảo sang
  board nhỏ lại, nên đảo giữ nhiệt tốt và sấy tốn ít điện.
- Đây là cách mô hình hóa nhiệt chuẩn trong kỹ thuật (mạch RC nhiệt, "lumped thermal network"),
  giống mạch điện: nhiệt độ như điện áp, công suất như dòng điện.

## Các con số cần nhớ

| Đại lượng | Giá trị | Nghĩa |
|---|---|---|
| Hằng số thời gian nhanh | 0,77 s | Chip BMI088 theo kịp nhiệt độ đảo sau chưa tới 1 s |
| Hằng số thời gian chính | 13 s | Đảo IMU nóng lên hoặc nguội đi: phần quyết định việc điều khiển |
| Hằng số thời gian chậm | khoảng 10 phút | Cả board ấm dần lên |
| Độ tăng nhiệt xác lập | khoảng 11 K cho mỗi 1 % duty | Giữ 40 °C trong phòng 26 °C cần khoảng 0,6 % duty |

Thêm vào đó: cảm biến nhiệt của BMI088 chỉ cập nhật mỗi 1,28 s và mỗi bước là 0,125 K. Đây là
lý do bài toán điều khiển khó: tín hiệu đo **chậm và thô** so với hằng số thời gian 13 s.

## Mô hình được làm ra thế nào (đủ để viết bài)

1. **Dữ liệu**: 20 chu kỳ sấy rồi nguội trên board thật (46 phút), ghi duty và nhiệt độ BMI088.
2. **Fit**: chọn các giá trị C và R sao cho mô phỏng khớp nhất với nhiệt độ đo (bình phương tối
   thiểu). Điện trở sấy lấy theo sơ đồ: 10 × 470 Ω song song = 47 Ω.
3. **Kiểm chứng**: giữ nguyên các giá trị đó, dự đoán 5 phiên đo **khác**, không dùng để fit.
   Kết quả khớp 93,6 % (sai số trung bình 0,12 K, chỉ khoảng 1 bước đo của cảm biến).
4. **So sánh**: mô hình bậc nhất đơn giản (FOPDT) chỉ khớp 89,5 %; mô hình 3 bình khớp tốt hơn.
5. **Kiểm tra hợp lý**: nhiệt dung của đảo tính từ kích thước và vật liệu (khoảng 0,16 J/K) trùng
   với giá trị fit ra (0,14 J/K).

## Câu hỏi phản biện có thể gặp

**"Mô hình có đúng không?"** Đã kiểm chứng trên 5 phiên độc lập, sai số khoảng 1 bước đo của cảm
biến. Thêm vào đó, mọi so sánh bộ điều khiển chính đều làm lại trên board thật (E3).

**"Sai số mô hình có làm lệch so sánh không?"** Mọi bộ được chỉnh trên **cùng** mô hình, cùng bộ
tối ưu, cùng số lần đánh giá, và được thử thêm trên 30 mô hình lệch ngẫu nhiên ±20 % (Monte
Carlo). Không bộ nào được lợi riêng từ mô hình.

**"Sao không dùng mô hình đơn giản hơn?"** Đã thử, mô hình bậc nhất khớp kém hơn rõ (89,5 % so với
93,6 %), nhất là ở pha nguội.

**"Tham số của board có chắc không?"** Không chắc từng con số riêng của phần board (nóng rất
chậm), vì dữ liệu chỉ có xung sấy ngắn. Nhưng phần quan trọng cho điều khiển (đảo IMU, 13 s) thì
xác định tốt. Có thể nói thẳng điều này trong bài: không ảnh hưởng tới kết luận về bộ điều khiển.

## Đoạn văn mẫu cho bài (tiếng Anh)

> *Plant model for tuning.* The heater, the BMI088 package and the board were represented by a
> three-node lumped thermal network driven by the heater power (10 × 470 Ω in parallel, 47 Ω). Its
> parameters were estimated by nonlinear least squares from a 46-min record of 20 heating cycles on
> the board and validated on five further sessions, where it reproduced the measured temperature
> with a 93.6 % fit (RMSE 0.12 K, about one sensor step), against 89.5 % for a first-order model.
> The model has time constants of 0.77 s, 13 s and about 10 min. It served only to tune the
> controllers; every controller was tuned on the same model by the same optimiser, and all
> comparisons were repeated on the board.
