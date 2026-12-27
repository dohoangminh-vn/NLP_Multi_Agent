# ITEM_08

**Bài 18 – Các lệnh vào ra đơn giản** · 45m_theory · 45 phút

## I. Mục tiêu
- **Kiến thức:** Biết và thực hiện được các câu lệnh vào, ra đơn giản (input, print) và thực hiện được một số chuyển đổi dữ liệu giữa các kiểu dữ liệu cơ bản (int, float, str) ([2] doc_name="SGK Tin học 10 - Kết nối tri thức với cuộc sống" bai_so=18 section_title="SAU BÀI NÀY EM SẼ:" page_number=97).
- **Năng lực chung:** Năng lực tự chủ và tự học qua việc tự thực hiện các chương trình Python tương tác với người dùng; năng lực giao tiếp và hợp tác khi thảo luận nhóm về các lỗi nhập dữ liệu.
- **Năng lực Tin học:** NLa/NLc: Sử dụng được câu lệnh input(), print() và các hàm ép kiểu int(), float(), str() để giải quyết bài toán tính toán đơn giản từ dữ liệu bàn phím ([2], [3], [4]).
- **Phẩm chất:** Chăm chỉ, cẩn thận khi viết câu lệnh, kiểm tra kiểu dữ liệu và xử lý các tình huống nhập sai định dạng.

## II. Thiết bị dạy học và học liệu
SGK Tin học 10 - Kết nối tri thức với cuộc sống, SBT Tin học 10, máy tính cài Python, máy chiếu.

## III. Tiến trình dạy học
### Hoạt động 1: Khởi động (5 phút)
- **Mục tiêu:** Tạo hứng thú và dẫn dắt học sinh vào sự cần thiết của việc nhập dữ liệu từ bàn phím và in dữ liệu ra màn hình.
- **Nội dung:** Giáo viên đặt vấn đề: Khi chơi game hoặc sử dụng ứng dụng, làm sao máy tính biết tên hoặc số tuổi của chúng ta để hiển thị lời chào như 'Bạn Nguyễn Hoà Bình 15 tuổi'? Chúng ta đã biết lệnh print() để in ra, vậy còn lệnh để máy tính nhận dữ liệu từ bàn phím là gì?
- **Sản phẩm:** Học sinh nhận biết được nhu cầu cần có lệnh nhập dữ liệu từ bàn phím bên cạnh lệnh in dữ liệu ra màn hình.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV đặt câu hỏi gợi mở về tình huống tương tác thực tế giữa người và máy tính.
  2. Thực hiện: HS suy nghĩ, trao đổi ngắn với bạn bên cạnh và trả lời.
  3. Báo cáo, thảo luận: Một số HS phát biểu ý kiến cá nhân.
  4. Kết luận, nhận định: GV nhận xét và dẫn vào bài mới: Tìm hiểu lệnh input(), print() và ép kiểu dữ liệu trong Python.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, SAU BÀI NÀY EM SẼ:, tr.97_: “Để tương tác với người sử dụng trong khi thực hiện chương trình, các ngôn ngữ lập trình có các câu lệnh để đưa dữ liệu ra màn hình hay nhập dữ liệu vào từ bàn phím.”

### Hoạt động 2: Hình thành kiến thức (18 phút)
- **Mục tiêu:** Tìm hiểu cú pháp và chức năng của lệnh input(), lệnh print() và các hàm ép kiểu int(), float().
- **Nội dung:** GV giới thiệu cú pháp lệnh input(): <biến> = input(<Dòng thông báo>) [5]. Hướng dẫn cách dùng lệnh print() và các hàm chuyển đổi kiểu dữ liệu int(), float(), str(). Lưu ý các lệnh int(), float() chỉ chuyển đổi được xâu ghi giá trị số trực tiếp, không chuyển đổi xâu có công thức [6].
- **Sản phẩm:** Ghi nhớ cú pháp input(), print() và hiểu tại sao cần ép kiểu khi nhập số từ bàn phím.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV chiếu nội dung SGK về lệnh input(), print() và ví dụ về ép kiểu.
  2. Thực hiện: HS quan sát SGK trang 97-99, ghi chép cấu trúc và thảo luận nhóm đôi về ví dụ.
  3. Báo cáo, thảo luận: Đại diện HS trình bày lại cú pháp và cách sử dụng hàm int(), float().
  4. Kết luận, nhận định: GV chuẩn hoá kiến thức trọng tâm về lệnh vào ra và ép kiểu dữ liệu.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, Hoạt động 1 Tìm hiểu chức năng của lệnh input(), tr.97_: “<biến> = input(<Dòng thông báo>)”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, Hoạt động 3 Tìm hiểu cách chuyển đổi giữa các kiểu dữ liệu, tr.99_: “Chú ý: Các lệnh int(), float() chỉ có thể chuyển đổi các xâu ghi giá trị số trực tiếp, không chuyển đổi xâu có công thức”

### Hoạt động 3: Luyện tập (12 phút)
- **Mục tiêu:** Thực hành viết lệnh vào ra đơn giản với 3 mức độ phân hoá (Cơ bản, Đạt chuẩn, Nâng cao).
- **Nội dung:** Học sinh làm các bài tập từ Phiếu học tập tương ứng với năng lực cá nhân (Cơ bản: điền khuyết; Đạt chuẩn: viết chương trình nhập/in cơ bản; Nâng cao: phân tích lỗi TypeError và sửa lỗi) [3], [4], [8].
- **Sản phẩm:** Hoàn thành các đoạn mã nguồn Python theo yêu cầu của phiếu học tập.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV phát Phiếu học tập phân hoá cho các nhóm/học sinh.
  2. Thực hiện: HS tự lập trình trên máy tính hoặc viết vào phiếu theo phân hoá.
  3. Báo cáo, thảo luận: HS lên bảng hoặc chiếu màn hình kết quả chạy chương trình.
  4. Kết luận, nhận định: GV nhận xét chung, sửa lỗi phổ biến cho học sinh.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, THỰC HÀNH. Nhập dữ liệu từ bàn phím bằng lệnh input()., tr.100_: “Nhiệm vụ 1. Viết chương trình nhập lần lượt ba số tự nhiên m, n, p, sau đó in ra tổng của ba số này.”

### Hoạt động 4: Vận dụng (10 phút)
- **Mục tiêu:** Giải bài toán thực tế tính toán từ dữ liệu nhập vào bàn phím (ví dụ tính diện tích hình thang hoặc bài toán tương tự) [9].
- **Nội dung:** Yêu cầu HS viết chương trình hoàn chỉnh tính diện tích hình thang với độ dài đáy trên, đáy dưới và chiều cao nhập từ bàn phím [9].
- **Sản phẩm:** Chương trình Python hoàn chỉnh, chạy đúng với các bộ dữ liệu kiểm thử.
- **Tổ chức thực hiện:**
  1. Chuyển giao: GV nêu yêu cầu bài toán tính diện tích hình thang.
  2. Thực hiện: HS viết chương trình độc lập, áp dụng lệnh input(), float() và biểu thức tính toán.
  3. Báo cáo, thảo luận: Trình bày mã nguồn và kết quả chạy thử trước lớp.
  4. Kết luận, nhận định: GV đánh giá, tổng kết bài học và dặn dò về nhà.
  - 📖 _SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 18, Bài tập 18.9, tr.39_: “18.9. Em hãy viết chương trình tính diện tích hình thang với độ dài đáy trên, đáy dưới và chiều cao được nhập vào từ bàn phím.”

## Phụ lục – Phiếu học tập
### Phiếu Cơ bản (Nhớ/Hiểu)
Điền vào chỗ trống hàm chuyển đổi kiểu phù hợp để chương trình nhập hai số nguyên a, b rồi in ra tổng a + b.
Đầu vào: 2 dòng, mỗi dòng một số nguyên.
Đầu ra: tổng của hai số.
```python
a = ___(input())
b = ___(input())
print(a + b)
```
<details><summary>Đáp án (GV)</summary>

```python
a = int(input())
b = int(input())
print(a + b)
```
</details>

### Phiếu Đạt chuẩn (Vận dụng)
Viết chương trình nhập chiều dài và chiều rộng của một hình chữ nhật (là số thực), tính và in ra chu vi và diện tích.
Đầu vào: dòng 1 là chiều dài, dòng 2 là chiều rộng.
Đầu ra: dòng 1 in chu vi, dòng 2 in diện tích.
```python
# Viết chương trình của bạn ở đây
```
<details><summary>Đáp án (GV)</summary>

```python
dai = float(input())
rong = float(input())
chu_vi = (dai + rong) * 2
dien_tich = dai * rong
print(chu_vi)
print(dien_tich)
```
</details>

### Phiếu Nâng cao (Phân tích/Sáng tạo)
Nhập một số nguyên dương n có đúng 3 chữ số và in ra tổng các chữ số của n. Dùng int() để ép kiểu dữ liệu nhập vào từ input(). Tách các chữ số bằng phép // và %.
Đầu vào: một số nguyên có 3 chữ số.
Đầu ra: tổng các chữ số.
```python
# Sửa lỗi và hoàn thiện chương trình
n = input()
# Gợi ý: cần ép kiểu int(n)

```
<details><summary>Đáp án (GV)</summary>

```python
n = int(input())
hang_tram = n // 100
hang_chuc = (n // 10) % 10
hang_don_vi = n % 10
tong = hang_tram + hang_chuc + hang_don_vi
print(tong)
```
</details>
