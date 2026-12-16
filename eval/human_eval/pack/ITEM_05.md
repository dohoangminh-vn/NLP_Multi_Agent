# ITEM_05

**Bài 26 – Hàm trong Python** · 90m_full · 90 phút

## I. Mục tiêu
- **Kiến thức:** Biết sử dụng một số hàm thiết kế sẵn trong thư viện chuẩn Python (như float, str, len, list) và hiểu khái niệm chương trình con (hàm). Tự định nghĩa được hàm bằng từ khóa def (có hoặc không có giá trị trả về return) và gọi hàm trong chương trình.
- **Năng lực chung:** Năng lực tự chủ và tự học (chủ động tìm hiểu các hàm có sẵn và cú pháp định nghĩa hàm), năng lực giao tiếp và hợp tác (thảo luận nhóm khi phân tích các đoạn code mẫu và làm phiếu học tập).
- **Năng lực Tin học:** NLa: Sử dụng được một số hàm thiết kế sẵn của Python (SGK Tin học 10 KNTT, tr.128); NLc: Tự định nghĩa và gọi được hàm bằng từ khóa def, sử dụng return trong chương trình (SGK Tin học 10 KNTT, tr.128-129).
- **Phẩm chất:** Chăm chỉ (tích cực thực hành lập trình), trung thực (tự làm bài tập trong các phiếu học tập), trách nhiệm (tuân thủ quy tắc lập trình và sử dụng hàm).

## II. Thiết bị dạy học và học liệu
Sách giáo khoa Tin học 10 (Kết nối tri thức), máy tính cài sẵn môi trường Python, máy chiếu, phiếu học tập 3 mức độ (Cơ bản, Đạt chuẩn, Nâng cao).

## III. Tiến trình dạy học
### Hoạt động 1: Khởi động (10 phút)
- **Mục tiêu:** Trò chơi giải mã bài toán lặp lại code và nhận diện nhu cầu sử dụng hàm.
- **Nội dung:** Giáo viên đưa ra bài toán yêu cầu tính tổng bình phương của 3 cặp số khác nhau. Học sinh nhận thấy việc lặp lại các đoạn code tính toán là dài dòng, từ đó dẫn đến nhu cầu gom nhóm thành một chương trình con (hàm) để tái sử dụng.
- **Sản phẩm:** Câu trả lời của học sinh về sự cần thiết của việc đóng gói đoạn code lặp lại thành hàm.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV đặt vấn đề và giao nhiệm vụ trò chơi ngắn: Viết các câu lệnh tính và in giá trị bình phương của 3 số a, b, c nhập vào từ bàn phím mà không dùng hàm.
  2. Thực hiện: HS suy nghĩ, nhận ra sự lặp lại của cấu trúc code và thảo luận cách khắc phục.
  3. Báo cáo, thảo luận: Đại diện HS trình bày khó khăn khi phải viết lặp lại các lệnh tương tự nhau.
  4. Kết luận, nhận định: GV nhận định, dẫn dắt vào bài mới: Để tránh lặp lại mã lệnh và tái sử dụng, Python cung cấp các hàm có sẵn và cho phép chúng ta tự định nghĩa hàm.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 26, Hoạt động 1 Tìm hiểu một số hàm của Python, tr.128_: “Python cung cấp sẵn nhiều hàm thực hiện những công việc khác nhau cho phép người dùng được tuỳ ý sử dụng khi viết chương trình bằng các câu lệnh gọi hàm tương ứng.”

### Hoạt động 2: Hình thành kiến thức (27 phút)
- **Mục tiêu:** Khám phá hàm có sẵn, cú pháp định nghĩa hàm và lệnh return.
- **Nội dung:** Tìm hiểu các hàm thiết kế sẵn float(), str(), len(), list() (SGK tr.128) và cú pháp định nghĩa hàm bằng từ khóa def, cách dùng lệnh return (SGK tr.129).
- **Sản phẩm:** Ghi chép và hiểu được cú pháp khai báo hàm, cách gọi hàm và ý nghĩa của lệnh return.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV yêu cầu HS quan sát SGK trang 128-129 để tìm hiểu các hàm có sẵn và cú pháp định nghĩa hàm.
  2. Thực hiện: HS đọc SGK, thảo luận cặp đôi về cú pháp: <tên hàm>(<danh sách tham số hàm>) và cấu trúc def <tên hàm>(<tham số>): ... return <giá trị>.
  3. Báo cáo, thảo luận: HS lên bảng viết lại cú pháp định nghĩa hàm và gọi hàm.
  4. Kết luận, nhận định: GV chuẩn hóa kiến thức, nhấn mạnh quy tắc định nghĩa hàm với từ khóa def và lệnh return.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 26, Hoạt động 1 Tìm hiểu một số hàm của Python, tr.128_: “<tên hàm>(<danh sách tham số hàm>)”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 26, Ví dụ 2. Cách viết hàm không trả lại giá trị., tr.129_: “def <tên hàm>(<tham số>):
    <khối lệnh>
    return <giá trị>”

### Hoạt động 3: Luyện tập (32 phút)
- **Mục tiêu:** Thực hành viết và gọi hàm qua hệ thống 3 phiếu học tập phân hóa (Cơ bản, Đạt chuẩn, Nâng cao).
- **Nội dung:** Học sinh hoàn thành các phiếu học tập tương ứng với năng lực cá nhân dưới sự hướng dẫn của giáo viên.
- **Sản phẩm:** Lời giải và mã nguồn Python hoàn chỉnh cho các phiếu học tập.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV phát 3 phiếu học tập (Cơ bản, Đạt chuẩn, Nâng cao) cho các nhóm/học sinh theo tỉ lệ 15%/45%/40%.
  2. Thực hiện: HS độc lập hoặc làm việc nhóm giải quyết các bài tập lập trình trong phiếu.
  3. Báo cáo, thảo luận: Đại diện HS trình bày code và kết quả chạy thử các test case.
  4. Kết luận, nhận định: GV nhận xét, sửa lỗi phổ biến và chốt lại kỹ năng viết hàm.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 26, LUYỆN TẬP, tr.130_: “1. Viết hàm với tham số là số tự nhiên n in ra các số là ước nguyên tố của n.”

### Hoạt động 4: Vận dụng (21 phút)
- **Mục tiêu:** Giải quyết bài toán thực tế viết hàm tìm ước nguyên tố và đếm chữ số trong xâu.
- **Nội dung:** Thực hiện bài tập Luyện tập 1 và 2 SGK trang 130 về viết hàm tìm ước nguyên tố và đếm chữ số trong xâu.
- **Sản phẩm:** Chương trình Python hoàn chỉnh giải quyết 2 bài toán vận dụng thực tế.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV yêu cầu HS làm bài tập Vận dụng: Viết hàm tìm ước nguyên tố và hàm numbers(s) đếm chữ số trong xâu (SGK tr.130).
  2. Thực hiện: HS viết chương trình áp dụng cấu trúc định nghĩa hàm và vòng lặp.
  3. Báo cáo, thảo luận: Trình chiếu mã nguồn và kết quả chạy chương trình trước lớp.
  4. Kết luận, nhận định: GV đánh giá cao các bài làm sáng tạo, tổng kết bài học.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 26, LUYỆN TẬP, tr.130_: “2. Viết hàm numbers(s) đếm số các chữ số có trong xâu s.
Ví dụ numbers("0101abc") = 4.”

## Phụ lục – Phiếu học tập
### Phiếu Cơ bản (Nhớ/Hiểu)
Điền từ khoá vào chỗ trống ___ để hàm lap_phuong(x) trả về x³; chương trình nhập n và in lap_phuong(n).
Đầu vào: một số nguyên n.
Đầu ra: n³.
```python
def lap_phuong(x):
    ___ x * x * x

n = int(input())
print(lap_phuong(n))
```
<details><summary>Đáp án (GV)</summary>

```python
def lap_phuong(x):
    return x * x * x

n = int(input())
print(lap_phuong(n))
```
</details>

### Phiếu Đạt chuẩn (Vận dụng)
Số hoàn hảo là số nguyên dương bằng tổng các ước thực sự của nó (các ước nhỏ hơn chính nó), ví dụ 6 = 1 + 2 + 3. Viết hàm tong_uoc(n) trả về tổng các ước thực sự của n, rồi dùng hàm này để kiểm tra số n nhập vào.
Đầu vào: một số nguyên dương n.
Đầu ra: dòng 1 là tổng các ước thực sự; dòng 2 là Số hoàn hảo hoặc Không phải số hoàn hảo.
```python
# Viết hàm tong_uoc(n) và chương trình chính ở đây
```
<details><summary>Đáp án (GV)</summary>

```python
def tong_uoc(n):
    s = 0
    for i in range(1, n):
        if n % i == 0:
            s = s + i
    return s

n = int(input())
t = tong_uoc(n)
print(t)
if t == n:
    print("Số hoàn hảo")
else:
    print("Không phải số hoàn hảo")
```
</details>

### Phiếu Nâng cao (Phân tích/Sáng tạo)
Viết hàm numbers(s) đếm số các chữ số có trong xâu s theo yêu cầu bài tập 2 SGK trang 130. Sau đó nhập một xâu s và gọi hàm để in kết quả.
Đầu vào: một xâu kí tự s.
Đầu ra: số lượng chữ số có trong s.
```python
# Viết hàm numbers(s) và chương trình chính ở đây
```
<details><summary>Đáp án (GV)</summary>

```python
def numbers(s):
    dem = 0
    for ch in s:
        if ch >= "0" and ch <= "9":
            dem = dem + 1
    return dem

s = input()
print(numbers(s))
```
</details>
