# ITEM_03

**Bài 18 – Các lệnh vào ra đơn giản** · 45m_theory · 45 phút

## I. Mục tiêu
- **Kiến thức:** Biết và thực hiện được các lệnh vào, ra đơn giản trong Python (input(), print()); thực hiện được việc chuyển đổi dữ liệu giữa các kiểu dữ liệu cơ bản bằng các hàm int(), float(), str().
- **Năng lực chung:** Năng lực tự chủ và tự học (chủ động tìm hiểu lệnh vào ra), năng lực giao tiếp và hợp tác (thảo luận nhóm khi thực hành trên phòng máy).
- **Năng lực Tin học:** NLb (Thực hiện giải quyết vấn đề bằng máy tính), NLc (Sử dụng và quản lý các phương tiện công nghệ thông tin).
- **Phẩm chất:** Chăm chỉ (rèn luyện kỹ năng lập trình), trung thực (trong học tập và thực hành), trách nhiệm (tuân thủ quy định phòng máy).

## II. Thiết bị dạy học và học liệu
Sách giáo khoa Tin học 10 - Kết nối tri thức, máy tính cá nhân của học sinh, phòng máy có cài đặt Python, máy chiếu.

## III. Tiến trình dạy học
### Hoạt động 1: Khởi động (5 phút)
- **Mục tiêu:** Tạo hứng thú, gợi mở vấn đề về sự cần thiết của việc tương tác (nhập/xuất dữ liệu) giữa người dùng và chương trình máy tính.
- **Nội dung:** Học sinh quan sát câu hỏi của giáo viên về cách chương trình nhận dữ liệu từ người dùng và đưa ra kết quả màn hình.
- **Sản phẩm:** Học sinh nhận biết được lệnh print() đã học dùng để ra màn hình, và cần có lệnh input() để nhập dữ liệu từ bàn phím.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV đặt câu hỏi: 'Em đã biết lệnh print() dùng để đưa dữ liệu ra màn hình. Vậy để nhập một dữ liệu bất kỳ từ bàn phím vào chương trình Python thì chúng ta dùng lệnh gì?'
  2. Thực hiện: HS suy nghĩ cá nhân, trao đổi nhanh với bạn bên cạnh.
  3. Báo cáo, thảo luận: Một số HS phát biểu ý kiến dự đoán.
  4. Kết luận, nhận định: GV dẫn dắt vào bài mới: Để hiểu rõ hơn cách sử dụng lệnh nhập input() và lệnh xuất print(), cũng như cách chuyển đổi kiểu dữ liệu, chúng ta vào Bài 18.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, SAU BÀI NÀY EM SẼ, tr.97_: “Để tương tác với người sử dụng trong khi thực hiện chương trình, các ngôn ngữ lập trình có các câu lệnh để đưa dữ liệu ra màn hình hay nhập dữ liệu vào từ bàn phím. Em đã biết Python có lệnh print() dùng để đưa dữ liệu ra màn hình. Để nhập dữ liệu từ bàn phím khi thực hiện chương trình, Python sử dụng câu lệnh input().”

### Hoạt động 2: Hình thành kiến thức (15 phút)
- **Mục tiêu:** Hiểu cú pháp và cách sử dụng lệnh input(), print() và các hàm chuyển đổi kiểu dữ liệu int(), float().
- **Nội dung:** Tìm hiểu chức năng của lệnh input(), cách gán giá trị nhập từ bàn phím cho biến và tìm hiểu các hàm chuyển đổi kiểu dữ liệu.
- **Sản phẩm:** Ghi nhớ cú pháp <biến> = input(<Dòng thông báo>) và cách dùng int(), float() để chuyển đổi xâu kí tự thành số.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV yêu cầu HS đọc SGK mục 1 (tr.97-98) và mục 3 (tr.99) tìm hiểu cú pháp lệnh input() và hàm chuyển đổi kiểu dữ liệu.
  2. Thực hiện: HS đọc tài liệu, quan sát ví dụ trên bảng/máy tính.
  3. Báo cáo, thảo luận: HS trình bày cú pháp lệnh input() và lưu ý khi dùng int(), float().
  4. Kết luận, nhận định: GV chuẩn hóa kiến thức: Lệnh input() luôn trả về kiểu xâu (str); cần dùng int() hoặc float() khi muốn nhập số; các hàm này không chuyển đổi được xâu có chứa biểu thức/công thức.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, Hoạt động 1 Tìm hiểu chức năng của lệnh input(), tr.97_: “<biến> = input(<Dòng thông báo>)”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, Hoạt động 3 Tìm hiểu cách chuyển đổi giữa các kiểu dữ liệu, tr.99_: “Chú ý: Các lệnh int(), float() chỉ có thể chuyển đổi các xâu ghi giá trị số trực tiếp, không chuyển đổi xâu có công thức”

### Hoạt động 3: Luyện tập (15 phút)
- **Mục tiêu:** Thực hành viết chương trình ngắn sử dụng input(), print() và chuyển đổi kiểu dữ liệu trên máy tính cá nhân theo phân hóa (15% Cơ bản, 45% Đạt chuẩn, 40% Nâng cao).
- **Nội dung:** Học sinh giải quyết các bài tập tương ứng với các phiếu học tập (Cơ bản, Đạt chuẩn, Nâng cao) trên máy tính.
- **Sản phẩm:** Mã nguồn Python hoàn chỉnh và chạy đúng các test case của từng phiếu học tập.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV giao Phiếu học tập số 1 (Cơ bản), số 2 (Đạt chuẩn), số 3 (Nâng cao) cho các đối tượng học sinh tương ứng.
  2. Thực hiện: HS sử dụng laptop cá nhân viết code Python, kiểm tra và chạy thử.
  3. Báo cáo, thảo luận: HS nộp bài hoặc báo cáo kết quả chạy chương trình trên máy.
  4. Kết luận, nhận định: GV nhận xét chung, chiếu code mẫu chuẩn xác cho từng mức độ.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, THỰC HÀNH, tr.100_: “Nhiệm vụ 1. Viết chương trình nhập lần lượt ba số tự nhiên m, n, p, sau đó in ra tổng của ba số này.”

### Hoạt động 4: Vận dụng (10 phút)
- **Mục tiêu:** Vận dụng kiến thức lệnh vào ra và chuyển đổi kiểu dữ liệu để giải quyết bài toán thực tế (tính diện tích hình thang).
- **Nội dung:** Giải bài tập 18.9 SBT: Viết chương trình tính diện tích hình thang với độ dài đáy trên, đáy dưới và chiều cao được nhập từ bàn phím.
- **Sản phẩm:** Đoạn chương trình Python tính chính xác diện tích hình thang.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV yêu cầu HS làm bài tập vận dụng: Nhập độ dài hai đáy và chiều cao hình thang, tính và in ra diện tích.
  2. Thực hiện: HS viết chương trình độc lập trên máy tính.
  3. Báo cáo, thảo luận: Mời 1 HS lên bảng hoặc chia sẻ màn hình trình bày kết quả.
  4. Kết luận, nhận định: GV đánh giá, tổng kết bài học, dặn dò về nhà.
  - 📖 _SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, Bài tập 18.9, tr.39_: “18.9. Em hãy viết chương trình tính diện tích hình thang với độ dài đáy trên, đáy dưới và chiều cao được nhập vào từ bàn phím.”

## Phụ lục – Phiếu học tập
### Phiếu Cơ bản (Nhớ/Hiểu)
Điền vào chỗ trống (...) để hoàn thành chương trình nhập vào một số nguyên và in ra số đó.
```python
x = ___ (input())
print(x)
```
<details><summary>Đáp án (GV)</summary>

```python
x = int(input())
print(x)
```
</details>

### Phiếu Đạt chuẩn (Vận dụng)
Viết chương trình nhập lần lượt ba số nguyên m, n, p, sau đó in ra tổng của ba số này.
```python
# Viết code của bạn ở đây
```
<details><summary>Đáp án (GV)</summary>

```python
m = int(input())
n = int(input())
p = int(input())
print(m + n + p)
```
</details>

### Phiếu Nâng cao (Phân tích/Sáng tạo)
Viết chương trình nhập độ dài đáy lớn (a), đáy nhỏ (b) và chiều cao (h) của hình thang (dạng số thực), sau đó tính và in ra diện tích hình thang theo công thức S = (a + b) * h / 2.
```python
# Viết code của bạn ở đây
```
<details><summary>Đáp án (GV)</summary>

```python
a = float(input())
b = float(input())
h = float(input())
s = (a + b) * h / 2
print(s)
```
</details>
