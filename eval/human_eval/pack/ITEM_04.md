# ITEM_04

**Bài 23 – Một số lệnh làm việc với dữ liệu danh sách** · 45m_practice · 45 phút

## I. Mục tiêu
- **Kiến thức:** - Nắm vững cách sử dụng toán tử in để kiểm tra sự tồn tại của phần tử trong danh sách ([1] tr. 115).
- Hiểu và vận dụng được các phương thức thao tác danh sách: append(), clear(), insert(), remove() ([2] tr. 117, [3] tr. 116, [5] tr. 116).
- Biết cách kết hợp toán tử in và lệnh for để duyệt danh sách ([6] tr. 115).
- **Năng lực chung:** - Năng lực tự chủ và tự học: Chủ động thực hiện các nhiệm vụ cá nhân và làm việc theo cặp trên máy tính.
- Năng lực giao tiếp và hợp tác: Phân công công việc hiệu quả giữa hai học sinh trong cặp (1 học sinh gõ mã, 1 học sinh kiểm tra và đổi vai qua các phiếu).
- **Năng lực Tin học:** NLa/NLc/NLe: Sử dụng được toán tử in và các phương thức append, clear, insert, remove để giải quyết các bài toán thao tác dữ liệu danh sách trên máy tính.
- **Phẩm chất:** - Cẩn thận, chính xác khi viết và kiểm tra câu lệnh Python.
- Tinh thần hợp tác, hỗ trợ bạn học trong các hoạt động thực hành theo cặp.

## II. Thiết bị dạy học và học liệu
- Sách giáo khoa Tin học 10 - Kết nối tri thức với cuộc sống ([1], [2], [3], [4], [5], [6]).
- Máy tính có cài sẵn Python, máy chiếu, bảng phụ và phiếu học tập phân hóa cho học sinh.

## III. Tiến trình dạy học
### Hoạt động 1: Khởi động (5 phút)
- **Mục tiêu:** Kiểm tra sự có mặt của phần tử bằng toán tử in và gợi mở nhu cầu sửa đổi, cập nhật danh sách trong lập trình.
- **Nội dung:** Học sinh tham gia trò chơi nhanh kiểm tra xem một phần tử có nằm trong danh sách hay không bằng toán tử in, qua đó thảo luận về nhu cầu thêm, bớt hoặc xoá dữ liệu trong danh sách.
- **Sản phẩm:** Câu trả lời đúng cho bài toán kiểm tra phần tử bằng toán tử in và nhận thức về các thao tác sửa đổi danh sách.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Giáo viên yêu cầu học sinh quan sát cú pháp toán tử in và đặt câu hỏi: Làm thế nào để biết nhanh một giá trị có thuộc danh sách hay không mà không cần duyệt từng phần tử thủ công?
  2. Thực hiện: Học sinh suy nghĩ cá nhân, trao đổi nhanh với bạn cùng bàn (theo cặp 2 HS/1 máy).
  3. Báo cáo, thảo luận: Đại diện một số cặp trình bày kết quả kiểm tra bằng toán tử in.
  4. Kết luận, nhận định: Giáo viên nhận xét, chính xác hóa kiến thức về toán tử in ([4] tr. 115) và dẫn dắt vào bài học về các lệnh làm việc, thay đổi dữ liệu danh sách.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 23, Ví dụ 1. Dùng toán tử in để kiểm tra một giá trị có nằm trong danh sách hay không., tr.115_: “<giá trị> in <danh sách>”

### Hoạt động 2: Hình thành kiến thức (12 phút)
- **Mục tiêu:** Khám phá toán tử in và các phương thức append, clear, insert, remove qua các ví dụ trong SGK.
- **Nội dung:** Tìm hiểu cú pháp và chức năng của toán tử in, lệnh clear(), phương thức insert(), append(), remove() theo SGK Tin học 10 Kết nối tri thức.
- **Sản phẩm:** Ghi chép và hiểu ý nghĩa của các lệnh: <giá trị> in <danh sách>, A.clear(), A.insert(), A.append(), A.remove().
- **Tổ chức thực hiện:**
  1. Chuyển giao: Giáo viên yêu cầu học sinh đọc nội dung SGK trang 115 - 117, quan sát các ví dụ về toán tử in ([1], [4], [6]), lệnh clear ([5]), và lệnh insert/append/remove.
  2. Thực hiện: Học sinh làm việc theo cặp, đọc SGK, gõ lại các ví dụ ngắn vào Python để quan sát kết quả thực tế dưới sự hỗ trợ của giáo viên đối với các lớp cần hỗ trợ.
  3. Báo cáo, thảo luận: Học sinh giải thích lại công dụng của từng phương thức append, clear, insert, remove và toán tử in.
  4. Kết luận, nhận định: Giáo viên chuẩn hóa kiến thức, nhấn mạnh cú pháp và chú ý khi sử dụng các phương thức làm việc với danh sách ([1], [2], [5], [6]).
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 23, Ví dụ 1. Lệnh clear() xoá toàn bộ một danh sách., tr.116_: “>>> A = [1,2,3,4,5]
>>> A.clear()
>>> A
[]”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 23, Ví dụ 2. Sử dụng toán tử in để duyệt từng phần tử của danh sách., tr.115_: “• Có thể duyệt nhanh từng phần tử của danh sách bằng toán tử in và lệnh for mà không cần sử dụng lệnh range().”

### Hoạt động 3: Luyện tập (20 phút)
- **Mục tiêu:** Thực hành trên máy theo cặp với 3 phiếu học tập phân hóa (Cơ bản, Đạt chuẩn, Nâng cao) về toán tử in và các phương thức append, clear, insert, remove.
- **Nội dung:** Học sinh chọn và giải quyết các bài tập trong phiếu học tập tương ứng với năng lực (50% Cơ bản, 40% Đạt chuẩn, 10% Nâng cao), thực hiện đổi vai trò gõ máy và kiểm tra giữa hai học sinh trong cặp.
- **Sản phẩm:** Mã nguồn Python hoàn chỉnh và kết quả chạy đúng các yêu cầu của phiếu học tập.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Giáo viên phân phát 3 phiếu học tập, hướng dẫn cách thức tổ chức theo cặp (1 HS gõ, 1 HS kiểm tra, đổi vai giữa các phiếu).
  2. Thực hiện: Học sinh thực hành trên máy tính, viết code, chạy thử và kiểm tra các test case.
  3. Báo cáo, thảo luận: Các cặp học sinh trình bày kết quả, giải thích đoạn code trước lớp.
  4. Kết luận, nhận định: Giáo viên tổng kết lỗi phổ biến, tuyên dương các cặp làm việc hiệu quả.
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 23, Ví dụ 3. Lệnh insert có chức năng chèn phần tử vào danh sách tại chỉ số cho trước., tr.117_: “Lệnh này chèn số 2 vào cuối danh sách A.”

### Hoạt động 4: Vận dụng (8 phút)
- **Mục tiêu:** Giải bài toán thực tế quản lý danh sách lớp hoặc dãy số bằng Python sử dụng các kiến thức đã học về danh sách.
- **Nội dung:** Giải bài tập vận dụng xử lý danh sách số nguyên (ví dụ: lọc số chẵn, đếm phần tử dương hoặc tìm phần tử lớn nhất/nhỏ nhất kết hợp thao tác danh sách) ([7], [8], [10]).
- **Sản phẩm:** Chương trình Python hoàn chỉnh giải quyết bài toán thực tế.
- **Tổ chức thực hiện:**
  1. Chuyển giao: Giáo viên giao bài toán vận dụng: Cho danh sách A gồm các số nguyên. Viết chương trình lọc và in ra danh sách các số chẵn có trong A ([7]), hoặc tìm phần tử lớn nhất ([10]).
  2. Thực hiện: Học sinh thảo luận theo cặp, viết chương trình vào máy tính.
  3. Báo cáo, thảo luận: Đại diện học sinh chia sẻ giải pháp và chạy thử chương trình với dữ liệu mẫu.
  4. Kết luận, nhận định: Giáo viên nhận xét, đánh giá và dặn dò về nhà.
  - 📖 _SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 23, Bài tập 23.3, tr.48_: “23.3. Cho A là một danh sách gồm các số nguyên. Em hãy viết các câu lệnh tạo và in ra danh sách B chỉ gồm các số chẵn có trong A.”
  - 📖 _SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 22, VẬN DỤNG, tr.114_: “Cho dãy số A. Viết chương trình tính giá trị và chỉ số của phần tử lớn nhất của A.”

## Phụ lục – Phiếu học tập
### Phiếu Cơ bản (Nhớ/Hiểu)
Danh sách môn học A cho trước. Điền vào hai chỗ trống ___: dùng toán tử in để kiểm tra môn x có trong A không, nếu có thì xoá x khỏi A bằng lệnh của danh sách.
Đầu vào: tên một môn học.
Đầu ra: danh sách A sau khi xử lí, in bằng print(A).
```python
A = ['Toan', 'Tin', 'Ly', 'Hoa']
x = input()
if ___ in A:
    A.___(x)
print(A)
```
<details><summary>Đáp án (GV)</summary>

```python
A = ['Toan', 'Tin', 'Ly', 'Hoa']
x = input()
if x in A:
    A.remove(x)
print(A)
```
</details>

### Phiếu Đạt chuẩn (Vận dụng)
Viết chương trình nhập n số nguyên, tạo danh sách B gồm các giá trị KHÁC NHAU theo thứ tự xuất hiện lần đầu (dùng toán tử not in), rồi in từng phần tử của B trên một dòng bằng lệnh for x in B.
Đầu vào: dòng đầu là n (n ≥ 0), n dòng tiếp theo mỗi dòng một số nguyên.
Đầu ra: dòng 1: Số giá trị khác nhau: <k> ; k dòng tiếp theo là các phần tử của B.
```python
n = int(input())
B = []
for i in range(n):
    x = int(input())
    if x not in B:
        B.append(x)
print('Số giá trị khác nhau:', len(B))
for x in B:
    print(x)
```
<details><summary>Đáp án (GV)</summary>

```python
n = int(input())
B = []
for i in range(n):
    x = int(input())
    if x not in B:
        B.append(x)
print('Số giá trị khác nhau:', len(B))
for x in B:
    print(x)
```
</details>

### Phiếu Nâng cao (Phân tích/Sáng tạo)
Cho danh sách A gồm n số nguyên đã sắp xếp tăng dần và một số x. Hãy chèn x vào A bằng lệnh insert() sao cho A vẫn tăng dần (không dùng sort). Gợi ý: tìm vị trí vt đầu tiên mà A[vt] ≥ x. Chú ý các trường hợp x nhỏ hơn mọi phần tử, x lớn hơn mọi phần tử, danh sách rỗng.
Đầu vào: dòng đầu là n (n ≥ 0), n dòng tiếp theo là các phần tử tăng dần, dòng cuối là x.
Đầu ra: danh sách A sau khi chèn, in bằng print(A).
```python
n = int(input())
A = []
for i in range(n):
    A.append(int(input()))
x = int(input())
vt = len(A)
for i in range(len(A)):
    if A[i] >= x:
        vt = i
        break
A.insert(vt, x)
print(A)
```
<details><summary>Đáp án (GV)</summary>

```python
n = int(input())
A = []
for i in range(n):
    A.append(int(input()))
x = int(input())
vt = len(A)
for i in range(len(A)):
    if A[i] >= x:
        vt = i
        break
A.insert(vt, x)
print(A)
```
</details>
