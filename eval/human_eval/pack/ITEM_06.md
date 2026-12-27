# ITEM_06

**Bài 24 – Xâu kí tự** · 45m_theory · 45 phút

## I. Mục tiêu
- **Kiến thức:** Hiểu và sử dụng được xâu kí tự trong Python: cách truy cập từng kí tự thông qua chỉ số (bắt đầu từ 0), sử dụng hàm len() để tính độ dài xâu, và dùng toán tử in để kiểm tra xâu con.
- **Năng lực chung:** Năng lực tự chủ và tự học, năng lực giao tiếp và hợp tác, năng lực giải quyết vấn đề và sáng tạo.
- **Năng lực Tin học:** NLa, NLc, NLd
- **Phẩm chất:** Chăm chỉ, trung thực, trách nhiệm trong việc hoàn thành các nhiệm vụ học tập lập trình.

## II. Thiết bị dạy học và học liệu
Phòng máy tính (1 HS/1 máy, HS có máy tính riêng), máy chiếu, SGK Tin học 10 - Kết nối tri thức.

## III. Tiến trình dạy học
### Hoạt động 1: Khởi động (5 phút)
- **Mục tiêu:** Tạo hứng thú, gợi mở vấn đề về xâu kí tự và cách truy cập phần tử.
- **Nội dung:** GV yêu cầu HS quan sát xâu s = "Thời khoá biểu" và dự đoán kết quả của len(s) và s[0].
- **Sản phẩm:** HS đưa ra được dự đoán độ dài và kí tự đầu tiên của xâu.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Chuyển giao nhiệm vụ: GV chiếu ví dụ xâu s = "Thời khoá biểu" [4], yêu cầu HS quan sát và trả lời câu hỏi về độ dài và kí tự tại chỉ số 0.
  2. Thực hiện: Thực hiện nhiệm vụ: HS suy nghĩ cá nhân, trao đổi nhanh với bạn bên cạnh.
  3. Báo cáo, thảo luận: Báo cáo, thảo luận: HS đứng dậy trả lời, các bạn khác nhận xét, bổ sung.
  4. Kết luận, nhận định: Kết luận, nhận định: GV đánh giá câu trả lời của HS và dẫn dắt vào bài học mới về xâu kí tự.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Ví dụ 1. Xâu kí tự và cách truy cập đến từng kí tự của xâu., tr.119_: “>>> s = "Thời khoá biểu"
>>> len(s)
14
>>> s[0]
'T'”

### Hoạt động 2: Hình thành kiến thức (15 phút)
- **Mục tiêu:** Hiểu khái niệm xâu kí tự, hàm len(), cách truy cập kí tự qua chỉ số từ 0 đến len()-1, và toán tử in.
- **Nội dung:** Tìm hiểu cú pháp và cách sử dụng xâu kí tự, hàm len(), truy cập chỉ số và kiểm tra xâu con.
- **Sản phẩm:** Ghi nhận kiến thức về xâu kí tự và các thao tác cơ bản.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Chuyển giao nhiệm vụ: GV trình bày về xâu kí tự là dãy các kí tự Unicode, không thay đổi được từng kí tự riêng lẻ [5], lệnh len() tính độ dài [2], và cách kiểm tra xâu con bằng toán tử in [3].
  2. Thực hiện: Thực hiện nhiệm vụ: HS đọc SGK trang 119-121, gõ thử các lệnh cơ bản trên Python.
  3. Báo cáo, thảo luận: Báo cáo, thảo luận: HS trình bày lại cách dùng chỉ số và hàm len().
  4. Kết luận, nhận định: GV chuẩn hóa kiến thức trọng tâm về xâu kí tự.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Ví dụ 1. Xâu kí tự và cách truy cập đến từng kí tự của xâu., tr.119_: “Lệnh len() sẽ tính độ dài của xâu hay số lượng các kí tự có trong xâu. Có thể truy cập từng kí tự của xâu thông qua chỉ số. Chỉ số bắt đầu từ 0.”

### Hoạt động 3: Luyện tập (15 phút)
- **Mục tiêu:** Thực hành giải quyết các bài tập cơ bản và đạt chuẩn về xâu kí tự trên phòng máy.
- **Nội dung:** HS hoàn thành Phiếu học tập Cơ bản và Đạt chuẩn.
- **Sản phẩm:** Mã nguồn Python chạy đúng các yêu cầu của phiếu học tập.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Chuyển giao nhiệm vụ: GV giao Phiếu học tập Cơ bản và Đạt chuẩn cho HS thực hành trên máy.
  2. Thực hiện: Thực hiện nhiệm vụ: HS viết code, chạy thử nghiệm với các test case.
  3. Báo cáo, thảo luận: Báo cáo, thảo luận: HS chia sẻ kết quả và giải thích code.
  4. Kết luận, nhận định: GV nhận xét chung, sửa các lỗi phổ biến khi thao tác với xâu.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, THỰC HÀNH, tr.121_: “Nhiệm vụ 2. Nhập một xâu kí tự S từ bàn phím rồi kiểm tra xem xâu S có chứa xâu con "10" không.”

### Hoạt động 4: Vận dụng (10 phút)
- **Mục tiêu:** Giải quyết bài toán nâng cao liên quan đến xâu kí tự (Ghèn xen kẽ hai xâu hoặc tìm phần chung).
- **Nội dung:** HS hoàn thành Phiếu học tập Nâng cao.
- **Sản phẩm:** Chương trình Python giải quyết bài toán xử lý xâu nâng cao.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Chuyển giao nhiệm vụ: GV giao bài tập Nâng cao (Bài 24.11 SBT tr.51) cho HS có năng lực tốt.
  2. Thực hiện: Thực hiện nhiệm vụ: HS lập trình độc lập trên máy cá nhân.
  3. Báo cáo, thảo luận: Báo cáo, thảo luận: Một số HS trình bày giải pháp của mình trước lớp.
  4. Kết luận, nhận định: GV tổng kết tiết học, dặn dò về nhà.
  - 📖 _SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Bài tập 24.11, tr.51_: “Cho trước hai xâu kí tự s1, s2. Viết đoạn chương trình in ra xâu kí tự bao gồm lần lượt các kí tự được lấy ra từ s1, s2. Nếu một trong hai xâu s1, s2 hết trước thì lấy tiếp từ xâu còn lại.”

## Phụ lục – Phiếu học tập
### Phiếu Cơ bản (Nhớ/Hiểu)
Viết chương trình nhập vào một xâu kí tự S từ bàn phím, sau đó in ra độ dài của xâu S. Điền vào chỗ trống:
s = input()
print(___)
```python
s = input()
print(___)
```
<details><summary>Đáp án (GV)</summary>

```python
s = input()
print(len(s))
```
</details>

### Phiếu Đạt chuẩn (Vận dụng)
Nhập một xâu kí tự S từ bàn phím. Kiểm tra xem xâu S có chứa xâu con "10" hay không. Nếu có in ra True, ngược lại in ra False.
```python
S = input()
kq = False
# Viết tiếp code ở đây
print(kq)
```
<details><summary>Đáp án (GV)</summary>

```python
S = input()
kq = False
if "10" in S:
    kq = True
print(kq)
```
</details>

### Phiếu Nâng cao (Phân tích/Sáng tạo)
Cho trước hai xâu kí tự s1 và s2 được nhập trên hai dòng. Viết chương trình in ra xâu kí tự bao gồm lần lượt các kí tự được lấy ra từ s1, s2. Nếu một trong hai xâu hết trước thì lấy tiếp từ xâu còn lại.
```python
s1 = input()
s2 = input()
# Viết code xử lý xen kẽ xâu
```
<details><summary>Đáp án (GV)</summary>

```python
s1 = input()
s2 = input()
i = 0
res = ""
while i < len(s1) or i < len(s2):
    if i < len(s1):
        res = res + s1[i]
    if i < len(s2):
        res = res + s2[i]
    i = i + 1
print(res)
```
</details>
