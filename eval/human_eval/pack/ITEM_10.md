# ITEM_10

**Bài 17 – Biến và lệnh gán** · 90m_full · 90 phút

## I. Mục tiêu
- **Kiến thức:** - Hiểu được khái niệm biến, quy tắc đặt tên biến hợp lệ và thực hiện được lệnh gán trong Python theo tài liệu [1] (tr.91), [2] (tr.91), [5] (tr.93).
- Viết và thực hiện được biểu thức số học với các toán tử cơ bản để tính toán giá trị và gán cho biến như trong tài liệu [3], [6] (tr.95), [7] (tr.92), [8] (tr.36).
- **Năng lực chung:** - Năng lực tự chủ và tự học: Chủ động nghiên cứu SGK, tìm hiểu quy tắc đặt tên biến và cách sử dụng lệnh gán.
- Năng lực giao tiếp và hợp tác: Thảo luận nhóm khi làm bài tập trắc nghiệm nhận diện tên biến hợp lệ và giải quyết các bài toán tính toán.
- **Năng lực Tin học:** NLa: Sử dụng được môi trường lập trình Python, thực hiện khai báo biến, lệnh gán và biểu thức số học.
NLc: Giải quyết được các bài toán tính toán thực tế bằng cách sử dụng biến và lệnh gán trong Python.
- **Phẩm chất:** - Chăm chỉ, cẩn thận khi tuân thủ đúng quy tắc đặt tên biến và viết câu lệnh gán.
- Trung thực, có trách nhiệm trong việc tự hoàn thành phiếu học tập phân hóa.

## II. Thiết bị dạy học và học liệu
- Sách giáo khoa Tin học 10 - Kết nối tri thức với cuộc sống, Sách bài tập Tin học 10.
- Máy tính, máy chiếu, môi trường lập trình Python.

## III. Tiến trình dạy học
### Hoạt động 1: Khởi động (10 phút)
- **Mục tiêu:** Tạo tâm thế học tập, dẫn dắt học sinh nhận biết sự cần thiết của việc lưu trữ giá trị bằng biến trong lập trình.
- **Nội dung:** Giáo viên đưa ra tình huống tính tiền mua sắm hoặc bài toán cần lưu lại kết quả tạm thời để tính tiếp, từ đó đặt vấn đề về khái niệm biến và lệnh gán.
- **Sản phẩm:** Học sinh nêu được nhu cầu cần lưu trữ giá trị vào tên gọi cụ thể để máy tính ghi nhớ và tính toán.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV nêu tình huống: Khi mua 4 quyển vở, mỗi quyển 25000 đồng và được giảm 10000 đồng, làm thế nào để lưu các con số này và tính tiền trên máy tính?
  2. Thực hiện: HS suy nghĩ cá nhân, thảo luận nhanh theo cặp đôi.
  3. Báo cáo, thảo luận: Một số HS phát biểu ý kiến, đề xuất cách lưu giá trị.
  4. Kết luận, nhận định: GV nhận xét, dẫn dắt vào bài học mới: Để lưu trữ và xử lý dữ liệu như vậy, Python sử dụng Biến và Lệnh gán.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 17, Hoạt động 1  Tìm hiểu khái niệm biến và lệnh gán, tr.91_: “Khi thực hiện lệnh gán, <giá trị> bên phải sẽ được gán cho <biến>.”

### Hoạt động 2: Hình thành kiến thức (27 phút)
- **Mục tiêu:** Hiểu khái niệm biến, cấu trúc lệnh gán và quy tắc đặt tên biến hợp lệ trong Python.
- **Nội dung:** GV hướng dẫn học sinh tìm hiểu cấu trúc lệnh gán `<biến> = <giá trị>` hoặc `<biến> = <biểu thức>`, quy tắc đặt tên biến và cách Python gán kiểu dữ liệu tại thời điểm gán.
- **Sản phẩm:** Ghi nhận được kiến thức trọng tâm về biến, lệnh gán và quy tắc đặt tên biến.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV yêu cầu HS đọc SGK trang 91-93 để tìm hiểu cấu trúc lệnh gán và quy tắc đặt tên biến.
  2. Thực hiện: HS đọc tài liệu, ghi chép ví dụ và trả lời câu hỏi về tên biến hợp lệ.
  3. Báo cáo, thảo luận: Đại diện HS trình bày các quy tắc đặt tên biến (chỉ gồm chữ cái, số, gạch dưới; không bắt đầu bằng số; phân biệt hoa thường).
  4. Kết luận, nhận định: GV chuẩn hóa kiến thức, nhấn mạnh cú pháp lệnh gán và các lưu ý khi đặt tên biến theo [1], [2], [5], [7].
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 17, Hoạt động 1  Tìm hiểu khái niệm biến và lệnh gán, tr.91_: “<biến> = <giá trị>”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 17, Hoạt động 1  Tìm hiểu khái niệm biến và lệnh gán, tr.93_: “Quy tắc đặt tên biến”

### Hoạt động 3: Luyện tập (32 phút)
- **Mục tiêu:** Thực hành trắc nghiệm và viết mã nguồn với 3 phiếu phân hóa về biến, lệnh gán và biểu thức số học.
- **Nội dung:** Học sinh chọn và giải quyết các bài tập trong 3 phiếu học tập phân hóa (Cơ bản, Đạt chuẩn, Nâng cao).
- **Sản phẩm:** Lời giải và mã nguồn Python hoàn chỉnh cho các phiếu học tập.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV phân phối 3 phiếu học tập tương ứng với năng lực học sinh (Cơ bản, Đạt chuẩn, Nâng cao).
  2. Thực hiện: HS làm việc độc lập hoặc theo nhóm trên máy tính để viết code và chạy thử.
  3. Báo cáo, thảo luận: HS trình bày kết quả, đại diện các nhóm lên bảng hoặc chiếu màn hình kết quả chạy chương trình.
  4. Kết luận, nhận định: GV nhận xét, tổng kết các lỗi thường gặp và chữa chi tiết từng phiếu.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 17, THỰC HÀNH, tr.95_: “Tạo và làm việc với biến, tính toán với các kiểu dữ liệu cơ bản trong Python.”

### Hoạt động 4: Vận dụng (21 phút)
- **Mục tiêu:** Giải bài toán thực tế tính toán tiền mua sắm hoặc đổi đơn vị đo lường sử dụng biến và lệnh gán.
- **Nội dung:** HS áp dụng kiến thức về biến và lệnh gán để viết chương trình giải quyết bài toán tính tiền mua sắm thực tế.
- **Sản phẩm:** Đoạn chương trình Python tính toán chính xác số tiền mua sắm hoặc đổi đơn vị theo yêu cầu bài toán.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV giao bài toán vận dụng: Tính tổng tiền mua sắm và tiền thừa dựa trên các biến don_gia, so_luong, giam_gia, tien_dua.
  2. Thực hiện: HS tự viết code vào máy tính, kiểm tra kết quả.
  3. Báo cáo, thảo luận: HS nộp sản phẩm hoặc trình bày code trước lớp.
  4. Kết luận, nhận định: GV đánh giá, biểu dương các HS hoàn thành tốt.
  - 📖 _SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 17, Bài tập 17.6, tr.36_: “Em hãy viết các lệnh gán cho x, y giá trị tương ứng là 2 và 3.1 sau đó tính giá trị của biểu thức”

## Phụ lục – Phiếu học tập
### Phiếu Cơ bản (Nhớ/Hiểu)
Điền vào chỗ trống ___ một lệnh gán đồng thời để hoán đổi giá trị của hai biến a và b.
Đầu vào: không có.
Đầu ra: một dòng: 8 3
```python
a = 3
b = 8
# Điền lệnh gán đồng thời vào chỗ trống để hoán đổi a và b
___
print(a, b)
```
<details><summary>Đáp án (GV)</summary>

```python
a = 3
b = 8
a, b = b, a
print(a, b)
```
</details>

### Phiếu Đạt chuẩn (Vận dụng)
Một bạn mua 4 quyển vở, mỗi quyển giá 25000 đồng, được giảm 10000 đồng trên tổng hoá đơn và đưa cho người bán 100000 đồng. Hãy dùng các biến don_gia, so_luong, giam_gia, tien_dua và lệnh gán để tính tổng tiền phải trả và tiền thừa.
Đầu vào: không có.
Đầu ra: dòng 1: Tổng tiền: 90000 ; dòng 2: Tiền thừa: 10000
```python
don_gia = 25000
so_luong = 4
giam_gia = 10000
tien_dua = 100000
# Viết các lệnh gán tính tong_tien và tien_thua

```
<details><summary>Đáp án (GV)</summary>

```python
don_gia = 25000
so_luong = 4
giam_gia = 10000
tien_dua = 100000
tong_tien = don_gia * so_luong - giam_gia
tien_thua = tien_dua - tong_tien
print("Tổng tiền:", tong_tien)
print("Tiền thừa:", tien_thua)
```
</details>

### Phiếu Nâng cao (Phân tích/Sáng tạo)
Chương trình dưới đây muốn "xoay vòng" ba biến: a nhận giá trị của b, b nhận giá trị của c, c nhận giá trị ban đầu của a. Kết quả đúng phải là 2 3 1, nhưng chương trình in ra 2 3 2.
Hãy lần vết giá trị các biến sau mỗi lệnh để tìm lỗi, rồi sửa lại bằng một biến trung gian tg (không dùng lệnh gán đồng thời).
Đầu vào: không có. Đầu ra: 2 3 1
```python
a = 1
b = 2
c = 3
a = b
b = c
c = a
print(a, b, c)
```
<details><summary>Đáp án (GV)</summary>

```python
a = 1
b = 2
c = 3
tg = a
a = b
b = c
c = tg
print(a, b, c)
```
</details>
