# ITEM_12

**Bài 24 – Xâu kí tự** · 90m_full · 90 phút

## I. Mục tiêu
- **Kiến thức:** - Hiểu được xâu kí tự (str) là dãy các kí tự Unicode, truy cập từng kí tự qua chỉ số bắt đầu từ 0 và tính chất bất biến của xâu (không thay đổi từng kí tự của xâu) ([2], [5]).
- Thực hiện được việc tính độ dài xâu bằng hàm len() và duyệt xâu kí tự bằng vòng lặp for, kết hợp toán tử in để kiểm tra xâu con ([3], [4]).
- **Năng lực chung:** - Năng lực tự chủ và tự học: Chủ động ôn tập kiến thức về danh sách và tìm hiểu kiểu dữ liệu xâu kí tự.
- Năng lực giao tiếp và hợp tác: Trao đổi nhóm khi thực hiện các bài tập thao tác với xâu kí tự.
- **Năng lực Tin học:** NLc: Giải quyết vấn đề với sự trợ giúp của máy tính thông qua việc viết chương trình xử lý xâu kí tự; NLe: Sử dụng các câu lệnh cơ bản, vòng lặp và điều kiện trong Python để xử lý xâu.
- **Phẩm chất:** - Chăm chỉ, cẩn thận khi viết mã nguồn và kiểm thử các trường hợp biên của xâu.
- Có tinh thần trách nhiệm trong học tập và thực hành lập trình.

## II. Thiết bị dạy học và học liệu
- Sách giáo khoa Tin học 10 - Kết nối tri thức với cuộc sống, máy tính, máy chiếu, phòng thực hành Python.

## III. Tiến trình dạy học
### Hoạt động 1: Khởi động (10 phút)
- **Mục tiêu:** Xử lí chuỗi văn bản và đặt vấn đề về xâu kí tự.
- **Nội dung:** Giáo viên yêu cầu học sinh quan sát ví dụ về xâu kí tự trong thực tế (như thời khóa biểu, văn bản) và thảo luận cách máy tính lưu trữ cũng như thao tác với từng kí tự.
- **Sản phẩm:** Học sinh nhận biết được xâu kí tự xuất hiện phổ biến trong lập trình và nêu được nhu cầu cần các công cụ để xử lý xâu.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV đưa ra ví dụ xâu "Thời khoá biểu" và đặt câu hỏi làm thế nào để truy cập từng chữ cái trong xâu đó.
  2. Thực hiện: HS suy nghĩ cá nhân, trao đổi cặp đôi để tìm câu trả lời dựa trên kiến thức về danh sách đã học.
  3. Báo cáo, thảo luận: Đại diện một số học sinh trình bày ý kiến trước lớp.
  4. Kết luận, nhận định: GV nhận xét, dẫn dắt vào bài học mới: xâu kí tự trong Python và các thao tác cơ bản.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Ví dụ 1. Xâu kí tự và cách truy cập đến từng kí tự của xâu., tr.119_: “s = "Thời khoá biểu"”

### Hoạt động 2: Hình thành kiến thức (30 phút)
- **Mục tiêu:** Tìm hiểu khái niệm xâu, chỉ số, tính bất biến của xâu và cách duyệt xâu.
- **Nội dung:** Giáo viên trình bày khái niệm xâu kí tự là dãy các kí tự Unicode, cách sử dụng hàm len() để tính độ dài, cách truy cập từng kí tự qua chỉ số từ 0 đến len(s)-1, tính bất biến của xâu, và cách dùng vòng lặp for hoặc toán tử in để duyệt xâu.
- **Sản phẩm:** Ghi chép và hiểu được cú pháp, ngữ nghĩa về xâu kí tự, cách duyệt xâu và kiểm tra xâu con.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV hướng dẫn học sinh tìm hiểu SGK trang 119-121 về khái niệm xâu, hàm len(), chỉ số và tính bất biến.
  2. Thực hiện: HS đọc SGK, quan sát ví dụ mã nguồn và thử nghiệm trên máy tính.
  3. Báo cáo, thảo luận: HS trả lời các câu hỏi ngắn của giáo viên về chỉ số của xâu và sự khác biệt giữa xâu và danh sách.
  4. Kết luận, nhận định: GV chuẩn hóa kiến thức: xâu là dãy kí tự Unicode, không thay đổi được từng phần tử, truy cập qua s[i], dùng len(s) lấy độ dài và toán tử in để kiểm tra xâu con.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Ví dụ 1. Xâu kí tự và cách truy cập đến từng kí tự của xâu., tr.119_: “Lệnh len() sẽ tính độ dài của xâu hay số lượng các kí tự có trong xâu. Có thể truy cập từng kí tự của xâu thông qua chỉ số. Chỉ số bắt đầu từ 0.”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Ví dụ 2. Quan sát các lệnh sau để thấy sự khác nhau giữa xâu và danh sách., tr.120_: “Xâu kí tự trong Python là dãy các kí tự Unicode. Xâu có thể được coi là danh sách các kí tự nhưng không thay đổi từng kí tự của xâu.”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, THỰC HÀNH, tr.121_: “Nhiệm vụ 2. Nhập một xâu kí tự S từ bàn phím rồi kiểm tra xem xâu S có chứa xâu con "10" không.”

### Hoạt động 3: Luyện tập (32 phút)
- **Mục tiêu:** Thực hành thao tác với xâu kí tự qua 3 mức độ phân hoá (Cơ bản, Đạt chuẩn, Nâng cao).
- **Nội dung:** Học sinh làm việc cá nhân hoặc theo nhóm hoàn thành các Phiếu học tập tương ứng với năng lực.
- **Sản phẩm:** Mã nguồn Python hoàn chỉnh cho các bài tập theo 3 mức độ.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV giao Phiếu học tập Cơ bản, Đạt chuẩn, Nâng cao cho các nhóm/học sinh.
  2. Thực hiện: HS viết code giải quyết các nhiệm vụ trong phiếu học tập trên máy.
  3. Báo cáo, thảo luận: HS trình bày kết quả, chạy thử chương trình trước lớp.
  4. Kết luận, nhận định: GV nhận xét, sửa lỗi phổ biến và tổng kết các lưu ý khi lập trình với xâu.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, THỰC HÀNH, tr.121_: “S = input("Nhập xâu kí tự bất kì: ")
kq = False”

### Hoạt động 4: Vận dụng (18 phút)
- **Mục tiêu:** Giải quyết bài toán kiểm tra xâu con và ghép xâu thực tế.
- **Nội dung:** Giải quyết bài toán kiểm tra sự xuất hiện của xâu con và bài toán kết hợp hai xâu kí tự theo yêu cầu thực tế.
- **Sản phẩm:** Chương trình Python thực hiện kiểm tra xâu con và ghép xâu.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV giao bài toán vận dụng (tương tự bài 24.11 SBT): Nhập hai xâu s1, s2 và tạo xâu mới bằng cách đan xen các kí tự từ s1 và s2.
  2. Thực hiện: HS thảo luận nhóm, viết chương trình hoàn chỉnh.
  3. Báo cáo, thảo luận: Các nhóm nộp sản phẩm và demo chương trình.
  4. Kết luận, nhận định: GV tổng kết bài học, dặn dò về nhà.
  - 📖 _SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Bài tập 24.11, tr.51_: “Cho trước hai xâu kí tự s1, s2. Viết đoạn chương trình in ra xâu kí tự bao gồm lần lượt các kí tự được lấy ra từ s1, s2.”

## Phụ lục – Phiếu học tập
### Phiếu Cơ bản (Nhớ/Hiểu)
Viết chương trình nhập vào một xâu s, sau đó dùng vòng lặp duyệt qua từng kí tự của xâu và đếm xem có bao nhiêu kí tự "a" (chữ thường) xuất hiện trong xâu s. In ra kết quả đếm.
```python
s = input()
count = 0
for i in range(len(s)):
    if s[i] == "a":
        count = ___
print(count)
```
<details><summary>Đáp án (GV)</summary>

```python
s = input()
count = 0
for i in range(len(s)):
    if s[i] == "a":
        count = count + 1
print(count)
```
</details>

### Phiếu Đạt chuẩn (Vận dụng)
Viết chương trình nhập xâu s và in ra xâu đảo ngược của s (không dùng phép cắt xâu). Gợi ý: duyệt chỉ số i từ len(s) - 1 về 0 và ghép dần từng kí tự s[i] vào xâu kết quả.
```python
s = input()
res = ""
for i in range(len(s) - 1, -1, -1):
    res = res + s[i]
print(res)
```
<details><summary>Đáp án (GV)</summary>

```python
s = input()
res = ""
for i in range(len(s) - 1, -1, -1):
    res = res + s[i]
print(res)
```
</details>

### Phiếu Nâng cao (Phân tích/Sáng tạo)
Viết chương trình kiểm tra một xâu s có đối xứng hay không khi BỎ QUA các dấu cách (ví dụ "taco cat" là đối xứng). Tạo xâu t chỉ gồm các kí tự khác dấu cách từ s, sau đó kiểm tra t có đối xứng hay không. In ra "Truong hop doi xung" hoặc "Khong doi xung".
```python
s = input()
t = ""
for i in range(len(s)):
    if s[i] != " ":
        t = t + s[i]
# Kiem tra xau t co doi xứng hay khong
doi_xung = True
n = len(t)
for i in range(n):
    if t[i] != t[n - 1 - i]:
        doi_xung = False
if doi_xung:
    print("Truong hop doi xung")
else:
    print("Khong doi xung")
```
<details><summary>Đáp án (GV)</summary>

```python
s = input()
t = ""
for i in range(len(s)):
    if s[i] != " ":
        t = t + s[i]
doi_xung = True
n = len(t)
for i in range(n):
    if t[i] != t[n - 1 - i]:
        doi_xung = False
if doi_xung:
    print("Truong hop doi xung")
else:
    print("Khong doi xung")
```
</details>
