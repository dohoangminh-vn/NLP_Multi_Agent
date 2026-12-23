# Evidence Bundle Completeness Evaluation (Bài 16–29)

- **Text corpus:** `860` chunks (`SHA-256: 099a15aecd39fe1596d7ae47ef0c5d8f495ca6eb409fefcba82c42037244f684`)
- **Figure corpus:** `10` reviewed figure chunks
- **Visual lessons in manifest:** `5` bài

## Tổng hợp đối chứng 2 chế độ

| Chỉ số | Baseline (Text-Only) | Component-Graded + Figures |
| --- | ---: | ---: |
| Evidence Bundle Completeness Rate | 14.29% | 50.00% |
| YCCĐ Coverage | 100.00% | 100.00% |
| Theory Coverage | 100.00% | 85.71% |
| Example Coverage | 14.29% | 64.29% |
| Visual Coverage (trên 5 bài có hình) | 0.00% | 100.00% |
| Số lượt truy hồi trung bình | 1.93 | 1.64 |
| Rò rỉ phạm vi (`bai_so > target_bai`) | 0 | 0 |

## Chi tiết từng bài (Component-Graded + Figures)

| Bài | Tên bài | Attempts | YCCĐ | Lý thuyết | Ví dụ | Có hình? | Lấy được hình? | Bundle OK | Leaks |
| ---: | --- | ---: | :---: | :---: | :---: | :---: | :---: | :---: | ---: |
| 16 | Ngôn ngữ lập trình bậc cao và Python | 1 | OK | OK | OK | Yes | OK | PASS | 0 |
| 17 | Biến và lệnh gán | 1 | OK | OK | OK | No | - | PASS | 0 |
| 18 | Các lệnh vào ra đơn giản | 2 | OK | OK | MISS | No | - | FAIL | 0 |
| 19 | Câu lệnh điều kiện If | 2 | OK | OK | MISS | Yes | OK | FAIL | 0 |
| 20 | Câu lệnh lặp For | 1 | OK | OK | OK | Yes | OK | PASS | 0 |
| 21 | Câu lệnh lặp While | 2 | OK | OK | OK | Yes | OK | PASS | 0 |
| 22 | Kiểu dữ liệu danh sách | 1 | OK | OK | OK | No | - | PASS | 0 |
| 23 | Một số lệnh làm việc với dữ liệu danh sách | 2 | OK | MISS | OK | No | - | FAIL | 0 |
| 24 | Xâu kí tự | 2 | OK | OK | MISS | No | - | FAIL | 0 |
| 25 | Một số lệnh làm việc với xâu kí tự | 1 | OK | OK | OK | No | - | PASS | 0 |
| 26 | Hàm trong Python | 2 | OK | OK | MISS | No | - | FAIL | 0 |
| 27 | Tham số của hàm | 2 | OK | OK | OK | No | - | PASS | 0 |
| 28 | Phạm vi của biến | 2 | OK | MISS | OK | No | - | FAIL | 0 |
| 29 | Nhận biết lỗi chương trình | 2 | OK | OK | MISS | Yes | OK | FAIL | 0 |
