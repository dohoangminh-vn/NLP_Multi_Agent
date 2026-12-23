# ITEM_01

**Bài 24 – Xâu kí tự** · 45m_theory · 45 phút

## I. Mục tiêu
- **Kiến thức:** Hiểu được xâu kí tự (str) là dãy các kí tự Unicode, truy cập từng kí tự qua chỉ số bắt đầu từ 0 và tính chất bất biến của xâu (không thay đổi được từng kí tự). Thực hiện được việc duyệt xâu kí tự bằng vòng lặp for và sử dụng toán tử in để kiểm tra xâu con theo SGK Tin học 10 Kết nối tri thức (tr. 119-121).
- **Năng lực chung:** Năng lực tự chủ và tự học (chủ động tìm hiểu các thao tác với xâu kí tự), năng lực giao tiếp và hợp tác (thảo luận nhóm khi thực hiện các nhiệm vụ lập trình xử lí xâu), năng lực giải quyết vấn đề và sáng tạo (vận dụng xâu kí tự vào các bài toán thực tế).
- **Năng lực Tin học:** NLa/NLc/NLe: Sử dụng được câu lệnh điều kiện, vòng lặp for và các hàm chuẩn (len, input, print) để giải quyết bài toán xử lý xâu kí tự; hiểu và tránh được lỗi IndexError khi truy cập sai chỉ số của xâu.
- **Phẩm chất:** Chăm chỉ (thực hành đầy đủ các bài tập lập trình), trung thực (tự làm bài và báo cáo kết quả chính xác), trách nhiệm (hợp tác tốt trong các hoạt động nhóm).

## II. Thiết bị dạy học và học liệu
Sách giáo khoa Tin học 10 (Kết nối tri thức), máy tính, máy chiếu, phòng máy thực hành Python.

## III. Tiến trình dạy học
### Hoạt động 1: Khởi động: Đặt vấn đề xử lí chuỗi văn bản với xâu kí tự (5 phút)
- **Mục tiêu:** Tạo hứng thú và dẫn dắt học sinh vào bài toán xử lí dữ liệu dạng văn bản (xâu kí tự).
- **Nội dung:** Giáo viên yêu cầu học sinh quan sát tình huống thực tế về việc nhập và xử lí xâu kí tự từ bàn phím.
- **Sản phẩm:** Học sinh nhận biết được sự cần thiết của kiểu dữ liệu xâu kí tự (str) trong lập trình.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Giáo viên đưa ra ví dụ nhập một xâu kí tự bất kì từ bàn phím [1] và đặt câu hỏi: Làm thế nào để máy tính có thể đọc, kiểm tra hoặc đếm số lượng kí tự trong một đoạn văn bản?
  2. Thực hiện: Học sinh suy nghĩ cá nhân, trao đổi nhanh với bạn bên cạnh.
  3. Báo cáo, thảo luận: Một số học sinh phát biểu ý kiến dự đoán.
  4. Kết luận, nhận định: Giáo viên nhận xét, dẫn dắt vào bài mới: Để làm được điều đó, chúng ta cùng tìm hiểu Bài 24: Xâu kí tự.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, THỰC HÀNH, tr.121_: “S = input("Nhập xâu kí tự bất kì: ")
kq = False”

### Hoạt động 2: Hình thành kiến thức: Khái niệm xâu kí tự, chỉ số và tính bất biến trong Python (18 phút)
- **Mục tiêu:** Hiểu khái niệm xâu kí tự, cách dùng hàm len(), truy cập phần tử qua chỉ số và tính bất biến.
- **Nội dung:** Tìm hiểu lý thuyết về xâu kí tự, ví dụ về chỉ số và tính chất không thay đổi được từng kí tự của xâu.
- **Sản phẩm:** Ghi chép và hiểu được cú pháp, đặc điểm của xâu kí tự.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Giáo viên giảng dạy dựa trên SGK: Xâu kí tự là dãy các kí tự Unicode. Xâu có thể coi là danh sách các kí tự nhưng không thay đổi được từng kí tự [5]. Độ dài xâu tính bằng hàm len() [2]. Truy cập từng kí tự qua chỉ số từ 0 đến len() - 1 [5].
  2. Thực hiện: Học sinh quan sát ví dụ mẫu trong SGK [4]: s = "Thời khoá biểu", len(s) cho kết quả 14, s[0] là 'T', s[10] là 'b'.
  3. Báo cáo, thảo luận: Học sinh lên bảng thực hiện nhanh một số câu hỏi trắc nghiệm ngắn về chỉ số xâu.
  4. Kết luận, nhận định: Giáo viên chuẩn hoá kiến thức: Xâu kí tự được đánh chỉ số từ 0, có tính bất biến và hỗ trợ hàm len().
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Ví dụ 1. Xâu kí tự và cách truy cập đến từng kí tự của xâu., tr.119_: “Lệnh len() sẽ tính độ dài của xâu hay số lượng các kí tự có trong xâu.”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, Ví dụ 2. Quan sát các lệnh sau để thấy sự khác nhau giữa xâu và danh sách., tr.120_: “Xâu kí tự trong Python là dãy các kí tự Unicode. Xâu có thể được coi là danh sách các kí tự nhưng không thay đổi từng kí tự của xâu.”

### Hoạt động 3: Luyện tập: Thực hành truy cập phần tử, tính độ dài và duyệt xâu với 3 mức độ (12 phút)
- **Mục tiêu:** Thực hành giải các bài tập lập trình ở 3 mức độ Cơ bản, Đạt chuẩn, Nâng cao.
- **Nội dung:** Học sinh làm việc với Phiếu học tập tương ứng theo phân hóa năng lực.
- **Sản phẩm:** Mã nguồn Python hoàn chỉnh cho các bài tập trong phiếu học tập.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Giáo viên phân phối Phiếu học tập (Cơ bản, Đạt chuẩn, Nâng cao) cho các nhóm/học sinh theo hồ sơ lớp.
  2. Thực hiện: Học sinh tự lập trình trên máy tính cá nhân hoặc thảo luận nhóm để hoàn thành đoạn mã.
  3. Báo cáo, thảo luận: Đại diện học sinh trình bày kết quả chạy thử chương trình với các test case.
  4. Kết luận, nhận định: Giáo viên nhận xét, sửa lỗi phổ biến (như lỗi tràn chỉ số IndexError).
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, THỰC HÀNH, tr.121_: “Nhiệm vụ 2. Nhập một xâu kí tự S từ bàn phím rồi kiểm tra xem xâu S có chứa xâu con "10" không.”

### Hoạt động 4: Vận dụng: Giải bài toán kiểm tra xâu con và xử lí xâu thực tế (10 phút)
- **Mục tiêu:** Vận dụng kiến thức duyệt xâu và toán tử in để giải quyết bài toán kiểm tra xâu con.
- **Nội dung:** Giải quyết bài toán tìm kiếm xâu con "10" trong xâu S bằng 2 cách theo SGK [3].
- **Sản phẩm:** Chương trình Python hoàn chỉnh kiểm tra xâu con.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Giáo viên yêu cầu học sinh áp dụng Hướng dẫn Nhiệm vụ 2 (SGK tr. 121): Dùng vòng lặp duyệt theo chỉ số hoặc dùng toán tử in để kiểm tra xâu "10" trong S [3].
  2. Thực hiện: Học sinh viết chương trình hoàn chỉnh vào vở và thực hành trên máy.
  3. Báo cáo, thảo luận: Học sinh chia sẻ cách tiếp cận của mình (dùng toán tử in nhanh gọn hay dùng vòng lặp duyệt chỉ số).
  4. Kết luận, nhận định: Giáo viên tổng kết bài học, nhấn mạnh tầm quan trọng của việc hiểu cấu trúc xâu kí tự khi lập trình.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 24, THỰC HÀNH, tr.121_: “Nhiệm vụ 2. Nhập một xâu kí tự S từ bàn phím rồi kiểm tra xem xâu S có chứa xâu con "10" không. Hướng dẫn. Cách 1. Nếu xâu S chứa xâu con "10" thì sẽ có chỉ số k mà S[k] = "1" và S[k+1] = "0". Cách 2. Dùng toán tử in để kiểm tra xâu "10" có là xâu con của S.”

## Phụ lục – Phiếu học tập
### Phiếu Cơ bản (Nhớ/Hiểu)
Điền phép so sánh vào chỗ trống ___ để chương trình đếm số lần kí tự "a" xuất hiện trong xâu s.
Đầu vào: một xâu s.
Đầu ra: số lần xuất hiện của "a".
```python
s = input()
count = 0
for i in range(len(s)):
    if s[i] ___ "a":
        count = count + 1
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
Đầu vào: một xâu s.
Đầu ra: xâu đảo ngược.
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
Kiểm tra xâu s có đối xứng hay không khi BỎ QUA các dấu cách (ví dụ "taco cat" là đối xứng). Tạo xâu t chỉ gồm các kí tự khác dấu cách trước khi so sánh, sau đó kiểm tra đối xứng.
Đầu vào: một xâu s.
Đầu ra: Doi xung hoặc Khong doi xung.
```python
s = input()
t = ""
for i in range(len(s)):
    if s[i] != " ":
        t = t + s[i]
is_pal = True
n = len(t)
for i in range(n):
    if t[i] != t[n - 1 - i]:
        is_pal = False
if is_pal:
    print("Doi xung")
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
is_pal = True
n = len(t)
for i in range(n):
    if t[i] != t[n - 1 - i]:
        is_pal = False
if is_pal:
    print("Doi xung")
else:
    print("Khong doi xung")
```
</details>
