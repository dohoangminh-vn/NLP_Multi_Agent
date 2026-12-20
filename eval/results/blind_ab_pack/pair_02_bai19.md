# Phiếu đánh giá mù — pair_02_bai19 (Bài 19, 45 phút)

## Hướng dẫn chấm 4 trục (thang 1–5)
- **visual_grounding**: Trực quan & bám sát học liệu gốc SGK (1-5): nhúng hình ảnh/sơ đồ khối, bảng Markdown gốc và trích dẫn chính xác SGK.
- **misconception_handling**: Xử lý ngộ nhận & phản ví dụ (1-5): có tình huống dễ sai khi lập trình (lỗi biên, lặp vô hạn...) kèm bảng chạy tay/giải thích để HS tự phát hiện.
- **differentiation_script**: Kịch bản điều chỉnh phân hóa tại lớp (1-5): nêu rõ hành động hỗ trợ nhóm Cơ bản và thử thách mở rộng cho nhóm Nâng cao.
- **time_feasibility**: Tính khả thi thời gian & trọng tâm ghi bảng (1-5): vừa vặn quỹ thời gian 45/90 phút, có hộp kiến thức trọng tâm + Exit Check; PHẠT NẶNG nếu viết dài lan man vượt quá thời lượng tiết học.

---

## Phương án A

### Bài 19: Câu lệnh điều kiện If
- Quỹ thời gian mục tiêu: 45 phút (45m_theory)
- Mục tiêu kiến thức: 
- Năng lực chung: 
- Năng lực Tin học: 
- Phẩm chất: 
- Thiết bị dạy học: 

#### Tiến trình hoạt động:

---

## Phương án B

### Bài 19: Câu lệnh điều kiện If
- Quỹ thời gian mục tiêu: 45 phút (45m_theory)
- Mục tiêu kiến thức: - Hiểu và viết được biểu thức lôgic sử dụng các phép so sánh (==, !=, >, <, >=, <=) và toán tử lôgic (and, or, not).
- Hiểu và vận dụng thành thạo cấu trúc điều khiển rẽ nhánh dạng thiếu (if) và dạng đủ (if-else), cũng như cấu trúc if-else lồng nhau trong Python.
- Năng lực chung: - Năng lực tự chủ và tự học: Chủ động nghiên cứu SGK, quan sát sơ đồ và tự trace code để hiểu bản chất luồng thực thi.
- Năng lực giao tiếp và hợp tác: Thảo luận nhóm hiệu quả khi phân tích các tình huống ngộ nhận và sửa lỗi chương trình.
- Năng lực giải quyết vấn đề và sáng tạo: Vận dụng cấu trúc rẽ nhánh để giải quyết các bài toán thực tế như tính tiền điện, kiểm tra năm nhuận, xếp loại học lực.
- Năng lực Tin học: NLa/NLc: Sử dụng đúng cú pháp các lệnh rẽ nhánh if, if-else và biểu thức lôgic trong Python để giải quyết bài toán phân nhánh; kiểm tra, phát hiện và sửa lỗi lôgic do sắp xếp sai thứ tự điều kiện trong cấu trúc rẽ nhánh.
- Phẩm chất: - Cẩn thận, tỉ mỉ trong việc tuân thủ quy tắc thụt lề (indentation) và dấu hai chấm (:) của Python.
- Trách nhiệm trong học tập, nghiêm túc khi làm việc nhóm và tư duy logic rõ ràng.
- Thiết bị dạy học: - Sách giáo khoa Tin học 10 - Bộ Kết nối tri thức với cuộc sống (trang 101, 102, 103).
- Sách bài tập Tin học 10 - Kết nối tri thức với cuộc sống (trang 110).
- Máy tính, máy chiếu, phần mềm lập trình Python IDLE.

#### Tiến trình hoạt động:
##### 1. Khởi động (5 phút)
- Mục tiêu: Tạo tình huống có vấn đề để học sinh nhận thấy sự cần thiết của câu lệnh điều kiện (rẽ nhánh) khi giải quyết các bài toán thực tế có nhiều trường hợp xảy ra.
- Nội dung: Giáo viên đưa ra bài toán: Nhập số tiền mua hàng, nếu tổng tiền lớn hơn 500 nghìn đồng thì được giảm 10% trên tổng hóa đơn, ngược lại giữ nguyên. Hỏi nếu chỉ dùng cấu trúc tuần tự (chỉ có các lệnh gán và tính toán bình thường) thì ta có thể giải quyết được tình huống này một cách linh hoạt không? Từ đó dẫn dắt vào bài học mới.
- Sản phẩm dự kiến: Học sinh nhận ra cấu trúc tuần tự không thể tự động quyết định thực hiện hay bỏ qua một đoạn mã theo điều kiện, từ đó có nhu cầu tìm hiểu câu lệnh điều kiện if.
- Bước 1 (Chuyển giao): Giáo viên đặt vấn đề thông qua bài toán thực tế về tính tiền mua hàng có điều kiện giảm giá, yêu cầu học sinh thảo luận cặp đôi trong 2 phút để tìm hướng giải quyết.
- Bước 2 (Thực hiện): Học sinh suy nghĩ cá nhân, trao đổi với bạn bên cạnh về cách dùng phép so sánh và hướng xử lý tình huống.
- Bước 3 (Báo cáo, thảo luận): Đại diện một số học sinh trình bày ý kiến; lớp nhận xét và bổ sung.
- Bước 4 (Kết luận, nhận định): Giáo viên tổng kết, ghi nhận ý kiến và dẫn dắt vào bài: Để máy tính có thể tự động kiểm tra điều kiện và thực hiện các hành động tương ứng, chúng ta sử dụng cấu trúc rẽ nhánh `if` và `if-else` (Bài 19).
- Trích dẫn học liệu: [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.101]

##### 2. Hình thành kiến thức (20 phút)
- Mục tiêu: Tìm hiểu biểu thức lôgic và cấu trúc lệnh rẽ nhánh if, if-else, if-else lồng nhau trong Python qua ngữ liệu SGK.
- Nội dung: 1. Tìm hiểu biểu thức lôgic và cấu trúc rẽ nhánh if / if-else (Hình 19.1, Hình 19.2).
2. Tìm hiểu câu lệnh rẽ nhánh dạng đủ if-else và rẽ nhánh lồng nhau (Hình 19.3).
3. Phân tích tình huống ngộ nhận về thứ tự điều kiện trong if-else lồng nhau và bảng chạy tay.

Nhiệm vụ 2.1. Tìm hiểu biểu thức lôgic và cấu trúc rẽ nhánh if / if-else (1. Biểu thức lôgic và câu lệnh if):
- Câu hỏi: Biểu thức lôgic trong Python chỉ nhận những giá trị nào?
- Câu hỏi: Quan sát Hình 19.1–19.2, khối lệnh bên trong `if` được nhận biết bằng quy tắc gì?
:::figure data/processed/figures/sgk_b19_p0101_fig19_1.png | Nhiệm vụ 2.1 – Tìm hiểu biểu thức lôgic và cấu trúc rẽ nhánh if / if-else
:::figure data/processed/figures/sgk_b19_p0102_fig19_2.png | Nhiệm vụ 2.1 – Tìm hiểu biểu thức lôgic và cấu trúc rẽ nhánh if / if-else

Nhiệm vụ 2.2. Rẽ nhánh dạng đủ if-else và rẽ nhánh lồng nhau (2. Câu lệnh rẽ nhánh dạng đủ và lồng nhau):
- Câu hỏi: Trong cấu trúc `if ... else:` lồng nhau, khi điều kiện `if` bên ngoài đã đúng thì nhánh `else:` phía sau có được kiểm tra nữa không?
- Câu hỏi: Quan sát Hình 19.3, khi `<Điều kiện>` nhận giá trị Đúng và Sai thì luồng thực thi lần lượt chạy khối lệnh nào?
:::figure data/processed/figures/sgk_b19_p0103_fig19_3.png | Nhiệm vụ 2.2 – Rẽ nhánh dạng đủ if-else và rẽ nhánh lồng nhau

Tình huống ngộ nhận & Phản ví dụ – Đặt điều kiện rộng trước điều kiện hẹp trong if-else lồng nhau:
HS viết `if diem >= 5.0:` ở nhánh ngoài trước khi kiểm tra `diem >= 8.0` trong nhánh `else:`, nên học sinh điểm 9.0 bị xếp loại Khá thay vì Giỏi.
```python
diem = 9.0
if diem >= 5.0:
    xeploai = "Kha"
else:
    if diem >= 8.0:
        xeploai = "Gioi"
    else:
        xeploai = "Chua dat"
print(xeploai)
```
Bảng chạy tay 3 bước phát hiện lỗi:
| Bước | Giá trị `diem` | Điều kiện kiểm tra | Kết quả nhánh | `xeploai` |
| --- | --- | --- | --- | --- |
| 1 | `9.0` | `diem >= 5.0` | `True` (vào nhánh 1) | `"Kha"` |
| 2 | `9.0` | Nhánh `else:` (`diem >= 8.0`) | Bị bỏ qua hoàn toàn | `"Kha"` |
| 3 | `9.0` | `print(xeploai)` | In ra `Kha` (sai!) | `"Kha"` |
- Sản phẩm dự kiến: Học sinh nắm vững bảng toán tử lôgic/so sánh, cú pháp câu lệnh if, if-else, biết cách thụt lề đúng quy định và hiểu cách tránh lỗi logic khi lồng các câu lệnh điều kiện.

Đáp án Nhiệm vụ 2.1:
- Chỉ nhận 1 trong 2 giá trị `True` hoặc `False` (kiểu `bool`).
- Viết thụt lề vào 4 khoảng trắng thẳng hàng sau dấu hai chấm `:`.

Đáp án Nhiệm vụ 2.2:
- Không, Python thực hiện xong nhánh `if` đúng rồi thoát khỏi cả khối `if-else`.
- Nhánh Đúng thực hiện Khối lệnh 1, nhánh Sai thực hiện Khối lệnh 2 rồi hợp nhất luồng thực thi.

Khắc phục phản ví dụ: Đặt điều kiện chặt nhất lên trước (`if diem >= 8.0:` rồi mới lồng `if diem >= 5.0:` trong nhánh `else:`).

| Toán tử | Ý nghĩa | Biểu thức mẫu | Kết quả (`a=5, b=3`) |
| --- | --- | --- | --- |
| `==`, `!=` | Bằng, khác | `a == b` | `False` |
| `>`, `<`, `>=`, `<=` | So sánh thứ tự | `a >= 5` | `True` |
| `and`, `or`, `not` | Kết hợp lôgic | `a > 0 and b > 0` | `True` |
- Bước 1 (Chuyển giao): Giáo viên yêu cầu học sinh quan sát SGK trang 101, 102, 103, kết hợp bảng ngữ liệu và trả lời các câu hỏi trong Nhiệm vụ 2.1 và 2.2.
- Bước 2 (Thực hiện): Học sinh đọc SGK, quan sát hình ảnh Hình 19.1, 19.2, 19.3, thảo luận nhóm để trả lời câu hỏi.
- Kịch bản điều chỉnh phân hóa:
  + Nhóm Cơ bản: Giáo viên nhắc nhở chú ý quy tắc thụt lề 4 khoảng trắng và dấu hai chấm `:` sau điều kiện. Nhìn sơ đồ Hình 19.1 để hiểu luồng Đúng / Sai.
  + Nhóm Nâng cao: Tự phân tích cách viết cấu trúc `if-else` lồng nhau cho bài toán xếp loại học lực.
- Bước 3 (Báo cáo, thảo luận): Đại diện các nhóm trình bày câu trả lời cho Nhiệm vụ 2.1 và 2.2. Các nhóm khác nhận xét, bổ sung.
- Bước 4 (Kết luận, nhận định): :::board
Kiến thức trọng tâm ghi bảng:
Câu lệnh `if <điều kiện>: <khối lệnh>` chỉ chạy khối lệnh khi biểu thức lôgic đúng (`True`). Với nhiều trường hợp loại trừ nhau, dùng `if ... else:` lồng nhau theo thứ tự từ điều kiện hẹp đến rộng.
:::
Giáo viên chuẩn hóa kiến thức trọng tâm:
- Kiến thức ghi bảng: Câu lệnh `if <điều kiện>: <khối lệnh>` chỉ chạy khối lệnh khi biểu thức lôgic đúng (`True`). Với nhiều trường hợp loại trừ nhau, dùng `if ... else:` lồng nhau theo thứ tự từ điều kiện hẹp đến rộng.
- Kiểm tra nhanh (Exit Check):
  + Câu 1: Với `n = 10`, đoạn `if n > 5: print('A')` và `else: if n > 8: print('B')` (lồng trong `else`) in ra gì? -> Đáp án: Chỉ in ra `A` vì nhánh `if` đầu đã đúng nên nhánh `else:` bị bỏ qua.
  + Câu 2: Biểu thức `5 <= x <= 10` khi `x = 12` trả về giá trị gì? -> Đáp án: `False`.
- Trích dẫn học liệu: [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.102]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.103]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.101]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.103]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.102 | Hình: Hình 19.2]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.103 | Hình: Hình 19.3]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.101 | Hình: Hình 19.1]

##### 3. Luyện tập (12 phút)
- Mục tiêu: Học sinh thực hành giải quyết các bài tập phân hóa theo 3 mức độ (Cơ bản, Đạt chuẩn, Nâng cao) nhằm củng cố câu lệnh điều kiện if, if-else và toán tử lôgic.
- Nội dung: Học sinh nhận phiếu học tập phù hợp với năng lực (Cơ bản: đọc hiểu, trace và điền khuyết; Đạt chuẩn: tự viết chương trình chuẩn SGK; Nâng cao: phân tích trường hợp biên và sửa lỗi logic).
- Sản phẩm dự kiến: Hoàn thành các đoạn code trên phiếu học tập, test thử nghiệm với các bộ dữ liệu kiểm thử (test cases).
- Bước 1 (Chuyển giao): Giáo viên phát 3 phiếu học tập (Cơ bản, Đạt chuẩn, Nâng cao) cho các nhóm học sinh tương ứng với tỉ lệ phân hóa của lớp.
- Bước 2 (Thực hiện): Học sinh đọc đề bài trong phiếu, tự viết code hoặc điền khuyết vào starter_code và chạy thử.
Kịch bản hỗ trợ phân hóa tại lớp:
- Nhóm Cơ bản (HS nhóm Cơ bản hay quên dấu `:` cuối dòng `if`/`else` hoặc quên thụt lề 4 dấu cách.): Nhắc HS nhìn sơ đồ Hình 19.1: sau `if <điều kiện>:` nhấn Enter, IDLE tự thụt lề; kiểm tra mũi tên Đúng/Sai.
- Nhóm Nâng cao (hoàn thành sớm): Viết lại phân loại học lực bằng `if-else` lồng nhau cho trường hợp biên `diem == 8.0` và `diem == 5.0` rồi kiểm tra bằng tay.
- Bước 3 (Báo cáo, thảo luận): Học sinh báo cáo kết quả, chiếu đoạn code hoặc đọc kết quả chạy thử của các test cases.
- Bước 4 (Kết luận, nhận định): Giáo viên nhận xét, chốt đáp án chuẩn cho từng phiếu học tập và lưu ý các lỗi thường gặp như thiếu dấu `:`, thụt lề sai hoặc đặt sai thứ tự điều kiện.
- Trích dẫn học liệu: [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.110]

##### 4. Vận dụng (8 phút)
- Mục tiêu: Vận dụng linh hoạt câu lệnh điều kiện if và biểu thức lôgic vào bài toán thực tế tính tiền điện tiêu thụ.
- Nội dung: Giải bài toán tính tiền điện theo bậc thang dựa trên tài liệu SBT Tin học 10 (Bài 19.12, trang 110).
- Sản phẩm dự kiến: Chương trình Python hoàn chỉnh tính tiền điện dựa vào số kW tiêu thụ và các đơn giá bậc thang bằng cách sử dụng cấu trúc `if-else` lồng nhau.
- Bước 1 (Chuyển giao): Giáo viên giao bài toán vận dụng: Viết chương trình nhập vào 4 đơn giá điện và số kW tiêu thụ, tính và in ra tổng số tiền điện phải trả theo phương pháp phân bậc thang.
- Bước 2 (Thực hiện): Học sinh làm việc cá nhân hoặc theo nhóm đôi, viết chương trình dựa trên đoạn code gợi ý ở tài liệu nguồn (SBT trang 110).
- Bước 3 (Báo cáo, thảo luận): Mời 1 học sinh lên bảng hoặc chia sẻ màn hình code của mình, chạy thử với một bộ dữ liệu đầu vào.
- Bước 4 (Kết luận, nhận định): Giáo viên đánh giá cao tinh thần làm việc của học sinh, nhấn mạnh tầm quan trọng của cấu trúc rẽ nhánh lồng nhau trong việc giải quyết các bài toán tính cước phí thực tế.
- Trích dẫn học liệu: [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 19, tr.110]

#### Phiếu học tập phân hóa:
- [Cơ bản | Nhớ/Hiểu]: Điền phép so sánh vào chỗ trống ___ để chương trình nhập số nguyên n và in ra "Chẵn" nếu n chẵn, ngược lại in "Lẻ".
Đầu vào: một số nguyên n.
Đầu ra: Chẵn hoặc Lẻ.
- [Đạt chuẩn | Vận dụng]: Năm nhuận là năm chia hết cho 400, hoặc chia hết cho 4 nhưng không chia hết cho 100. Viết chương trình nhập một năm, in "Năm nhuận" hoặc "Không nhuận" (dùng and/or, không dùng elif).
Đầu vào: một số nguyên dương.
Đầu ra: Năm nhuận hoặc Không nhuận.
- [Nâng cao | Phân tích/Sáng tạo]: Xếp loại theo điểm d (0 ≤ d ≤ 10): d ≥ 8: Giỏi; 6.5 ≤ d < 8: Khá; 5 ≤ d < 6.5: Trung bình; d < 5: Yếu.
Sửa lại lỗi logic do thứ tự điều kiện bằng cách dùng if-else lồng nhau (không dùng elif). Kiểm tra kĩ các giá trị biên 8, 6.5, 5.
Đầu vào: một số thực d.
Đầu ra: Giỏi / Khá / Trung bình / Yếu.
