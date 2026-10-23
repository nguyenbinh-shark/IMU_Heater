# Chi phí tính của các bộ điều khiển

Đo trên máy chủ (gcc -O2, bản C của firmware), thời gian tốt nhất trong 5 lượt × 400 000 lần cập nhật, tham số đã tune. Chỉ so tương đối; số trên STM32 lấy từ trường `cycles` (DWT) khi chạy E3.

| Bộ | CTRL | ns mỗi lần cập nhật | so với PI | ns cấu hình (một lần) |
|---|---|---|---|---|
| Vendor | 0 | 2.8 | 0.2× | 106 |
| PI+FF | 1 | 11.5 | 1.0× | 148 |
| Fuzzy+FF | 2 | 4383.4 | 381.2× | 6732 |
| HAC+FF | 3 | 20.5 | 1.8× | 250 |
| Fuzzypure+FF | 4 | 4543.3 | 395.1× | 6402 |
| HACpure+FF | 5 | 17.8 | 1.5× | 296 |
| FuzzypurePI+FF | 6 | 4351.7 | 378.4× | 6418 |
| HACpurePI+FF | 7 | 19.7 | 1.7× | 290 |
| FuzzypurePI15+FF | 8 | 8968.2 | 779.8× | 13180 |
| HACpurePI15+FF | 9 | 22.5 | 2.0× | 400 |
| HACpurePI4H+FF | 10 | 20.9 | 1.8× | 302 |
| FuzzypurePI4H+FF | 11 | 6482.3 | 563.7× | 9634 |

Kích thước mã Cortex-M7 (firmware/build/controllers.o, byte):

| Hàm | Byte |
|---|---|
| `bilinear` | 462 |
| `tri_memberships` | 212 |
| `hedge_node` | 104 |
| `hedge4_node` | 244 |
| `ctrl_update` | 920 |
| `ctrl_configure` | 1736 |

Bộ nhớ: mọi loại dùng chung một `ctrl_t` (mảng NL_MAX = 15 nhãn; bảng hàm liên thuộc ra của FC 15 × 201 float = 12 KB).
