Đối chiếu nhịp cập nhật điều khiển — 30/10/2026

Firmware giữ nguyên. Cơ chế trong `rig.c` gọi điều khiển khi thanh ghi nhiệt đổi giá trị, hoặc khi hết chu kỳ 1.280 ms cộng khoảng chờ 40 ms. Bản mô phỏng dùng để tìm tham số trước đó gọi theo nhịp đều 1,28 s.

Đã tái hiện đúng toàn bộ thời điểm, giá trị thanh ghi và cờ kích hoạt của năm lượt pilot, bắt đầu từ sự kiện đổi thanh ghi đầu tiên của mỗi lượt. Không phát hiện mất mẫu C. Bước điều khiển thực tế trong pilot nằm trong khoảng 1,16–1,32 s, trung bình khoảng 1,276 s. Đây chưa phải phép đo độc lập chu kỳ chuyển đổi bên trong BMI088.

Trình mô phỏng 20 ms mới dùng nguyên mã bộ điều khiển và tái hiện cơ chế gọi của firmware. Đã kiểm tra bằng vòng nhiệt Python độc lập cho bốn bộ điều khiển, cả hai cơ chế gọi; tám đường mô phỏng khớp toàn bộ cột. Kiểm tra với trình mô phỏng cũ khi trễ nằm đúng lưới 0,32 s cho cùng kết quả mẫu đo/lệnh điều khiển và chênh nhiệt mô hình dưới 4e-12 K. Trường hợp trễ không nằm trên lưới có xấp xỉ nội suy khác nhau; lần kiểm tra ban đầu dừng và được lưu riêng, không nới dung sai để cho qua.

Đã chạy 2.016 mô phỏng có đối chiếu: hai mô hình nhiệt cố định, hai giả thiết chu kỳ chuyển đổi, 36 điều kiện nhiễu/trễ trên mỗi tổ hợp, bảy bộ tham số/bộ điều khiển, hai cơ chế gọi. Trong từng cặp đối chiếu, mô hình, môi trường và nhiễu vật lý giả lập giống hệt nhau. Đây là mô phỏng phân tích độ nhạy, không phải dữ liệu phần cứng mới và không phải kiểm định mô hình nhiệt.

Với bộ HAC của pilot gần nhất, thay nhịp đều bằng cơ chế gọi thực tế làm RMS số đọc giả lập thay đổi khoảng -0,9% đến +1,0% trên các trung bình đã xét. HAC vẫn có RMS cao hơn PI khoảng 3,7–7,1%. Vì vậy, kết quả này chưa giải thích được mức HAC cao hơn PI 21,9% trong pilot thực. Không có căn cứ sửa firmware hay thay chu kỳ danh định của bộ điều khiển từ phép kiểm tra này.

Không chọn hoặc nạp bộ tham số mới từ phép đối chiếu. Tiêu chí pilot và 20 lượt kiểm chứng phần cứng giữ nguyên, tính trên tất cả mẫu BMI088 hợp lệ. Các kết quả nhiệt độ thật bên trong mô phỏng không thay thế được phép đo nhiệt độc lập; người dùng đã xác nhận không có đầu đo này.

Dữ liệu chi tiết: `simulation.csv`, `summary.csv`, `gate_effect.csv`, `result.json`, `coarse_equivalence.json`; nguồn và hàm băm ở `source_hashes.json`.
