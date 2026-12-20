# Phiếu đánh giá mù — pair_07_bai20 (Bài 20, 45 phút)

## Hướng dẫn chấm 4 trục (thang 1–5)
- **visual_grounding**: Trực quan & bám sát học liệu gốc SGK (1-5): nhúng hình ảnh/sơ đồ khối, bảng Markdown gốc và trích dẫn chính xác SGK.
- **misconception_handling**: Xử lý ngộ nhận & phản ví dụ (1-5): có tình huống dễ sai khi lập trình (lỗi biên, lặp vô hạn...) kèm bảng chạy tay/giải thích để HS tự phát hiện.
- **differentiation_script**: Kịch bản điều chỉnh phân hóa tại lớp (1-5): nêu rõ hành động hỗ trợ nhóm Cơ bản và thử thách mở rộng cho nhóm Nâng cao.
- **time_feasibility**: Tính khả thi thời gian & trọng tâm ghi bảng (1-5): vừa vặn quỹ thời gian 45/90 phút, có hộp kiến thức trọng tâm + Exit Check; PHẠT NẶNG nếu viết dài lan man vượt quá thời lượng tiết học.

---

## Phương án A

### Bài 20: Câu lệnh lặp For
- Quỹ thời gian mục tiêu: 45 phút (45m_theory)
- Mục tiêu kiến thức: - Hiểu được cấu trúc lặp với số lần biết trước for kết hợp hàm range() trong Python theo SGK Tin học 10 - Kết nối tri thức.
- Viết và thực hiện được chương trình sử dụng câu lệnh lặp for (kết hợp rẽ nhánh if) giải các bài toán tính tổng, đếm hoặc kiểm tra.
- Năng lực chung: - Năng lực tự chủ và tự học: Chủ động nghiên cứu SGK, tìm hiểu cú pháp và cách hoạt động của lệnh lặp for.
- Năng lực giao tiếp và hợp tác: Thảo luận nhóm hiệu quả khi phân tích ví dụ, trace code và giải quyết các phiếu học tập phân hoá.
- Năng lực giải quyết vấn đề và sáng tạo: Vận dụng linh hoạt cấu trúc lặp for và rẽ nhánh if để giải các bài toán lập trình thực tế.
- Năng lực Tin học: NLa/NLc/NLe: Sử dụng thành thạo câu lệnh lặp với số lần biết trước for và hàm range() trong Python để giải quyết các bài toán tính tổng, đếm, kiểm tra điều kiện.
- Phẩm chất: - Chăm chỉ: Cẩn thận trong từng dòng code, thực hiện đúng quy tắc cú pháp Python.
- Trách nhiệm: Hợp tác tích cực trong các hoạt động nhóm và hoàn thành đầy đủ phiếu học tập.
- Thiết bị dạy học: - Sách giáo khoa Tin học 10 - Kết nối tri thức với cuộc sống, Sách bài tập Tin học 10.
- Máy tính, máy chiếu, phần mềm lập trình Python.

#### Tiến trình hoạt động:
##### 1. Khởi động (5 phút)
- Mục tiêu: Đặt vấn đề với bài toán tính tổng nhiều số và giới thiệu cấu trúc lặp for.
- Nội dung: Giáo viên đưa ra bài toán tính tổng các số từ 0 đến 9 hoặc tính tổng nhiều số liên tiếp mà nếu dùng lệnh gán thủ công sẽ rất dài, từ đó dẫn dắt học sinh đến cấu trúc lặp với số lần biết trước for trong Python.
- Sản phẩm dự kiến: Học sinh nhận thấy sự cần thiết của cấu trúc lặp và bước đầu làm quen với khái niệm lệnh lặp for trong Python.
- Bước 1 (Chuyển giao): Giáo viên nêu vấn đề: 'Để tính tổng các số từ 0 đến 9, nếu viết S = 0 + 1 + 2 + ... + 9 thì rất dài. Nếu cần tính tổng đến 1000 số thì sao? Python có hỗ trợ cấu trúc nào giúp thực hiện việc lặp lại các câu lệnh không?'
- Bước 2 (Thực hiện): Học sinh suy nghĩ cá nhân, trao đổi nhanh với bạn bên cạnh để tìm hướng giải quyết.
- Bước 3 (Báo cáo, thảo luận): Học sinh xung phong trả lời, đưa ra ý kiến nhận diện bài toán lặp.
- Bước 4 (Kết luận, nhận định): Giáo viên nhận xét, dẫn dắt vào bài học mới: Bài 20 – Câu lệnh lặp For.
- Trích dẫn học liệu: [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.105]

##### 2. Hình thành kiến thức (20 phút)
- Mục tiêu: Khám phá cú pháp lệnh for, hàm range() và kết hợp rẽ nhánh if qua ví dụ SGK.
- Nội dung: Học sinh tìm hiểu ngữ liệu SGK về hàm range(10), range(n), range(1, n+1), cấu trúc khối lệnh của for và ví dụ kết hợp if để đếm bội số.
- Sản phẩm dự kiến: Hiểu rõ cú pháp lệnh for, ý nghĩa của hàm range() và cách kết hợp với if; nắm vững sơ đồ khối hoạt động của lệnh for.
- Bước 1 (Chuyển giao): Giáo viên yêu cầu học sinh đọc SGK trang 105 - 106, quan sát Hình 20.1 và các đoạn code mẫu để tìm hiểu cú pháp lệnh for và hàm range().
- Bước 2 (Thực hiện): Học sinh làm việc theo cặp, thảo luận các nhiệm vụ học tập:
- Nhiệm vụ 2.1: Phân tích đoạn code tính tổng S = 0 + ... + 9 dùng range(10).
- Nhiệm vụ 2.2: Phân tích cú pháp lệnh for và ý nghĩa của range(n), range(1, n+1).
- Nhiệm vụ 2.3: Tìm hiểu Ví dụ 2 (đếm số bội của 3 nhỏ hơn 20).
*(Kịch bản điều chỉnh phân hóa tại lớp: Nhóm Cơ bản tập trung trace từng bước lệnh range(10) và range(n); Nhóm Nâng cao phân tích sâu sự khác biệt giữa range(n) và range(1, n+1) cũng như điều kiện kết hợp với if trong Ví dụ 2).*
- Bước 3 (Báo cáo, thảo luận): Đại diện các nhóm trình bày kết quả thảo luận trước lớp; các nhóm khác nhận xét, bổ sung.
- Bước 4 (Kết luận, nhận định): Giáo viên chuẩn hóa kiến thức trọng tâm:
:::board
- Cú pháp:
  for <i> in range(n):
      <khối lệnh>
- Hàm range(n) trả lại vùng giá trị gồm n số từ 0 đến n-1.
- Có thể kết hợp lệnh for với rẽ nhánh if để đếm hoặc kiểm tra điều kiện (ví dụ: k%3 == 0).
Exit Check 1: Lệnh range(5) trả về các giá trị nào?
Exit Check 2: Đoạn code sau in ra gì?
  S = 0
  for k in range(3):
      S = S + k
  print(S)
:::

- Trích dẫn học liệu: [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.105]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.106]

##### 3. Luyện tập (12 phút)
- Mục tiêu: Thực hành trace code và viết chương trình cơ bản với 3 phiếu học tập phân hoá.
- Nội dung: Học sinh thực hiện 3 phiếu học tập phân hoá tương ứng với các mức độ: Cơ bản (điền khuyết, trace code), Đạt chuẩn (viết chương trình chuẩn), Nâng cao (sửa lỗi lôgic, xử lý trường hợp biên).
- Sản phẩm dự kiến: Hoàn thành các bài tập trong phiếu học tập với mã nguồn Python chính xác và đúng kết quả đầu ra.
- Bước 1 (Chuyển giao): Giáo viên phát 3 phiếu học tập tương ứng với các nhóm đối tượng học sinh (Cơ bản, Đạt chuẩn, Nâng cao).
- Bước 2 (Thực hiện): Học sinh tự lực hoặc trao đổi nhóm hoàn thành phiếu học tập của mình:
- Phiếu Cơ bản: Điền bước nhảy vào range() để in số lẻ.
- Phiếu Đạt chuẩn: Viết chương trình tính n! dùng lệnh for.
- Phiếu Nâng cao: Sửa lỗi kiểm tra nguyên tố với n = 0, n = 1.
- Bước 3 (Báo cáo, thảo luận): Học sinh đại diện các mức trình bày lời giải hoặc chạy thử chương trình trên bảng/máy chiếu.
- Bước 4 (Kết luận, nhận định): Giáo viên tổng kết các lỗi thường gặp, khẳng định lại cách dùng đúng của lệnh for và range().
- Trích dẫn học liệu: [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.43]

##### 4. Vận dụng (8 phút)
- Mục tiêu: Giải quyết bài toán thực tế đếm số và kiểm tra điều kiện dùng lệnh lặp for.
- Nội dung: Học sinh vận dụng kiến thức về lệnh lặp for và câu lệnh điều kiện if để giải quyết bài toán thực tế (ví dụ: tính tổng bình phương từ 1 đến 10 theo Bài tập 20.3 SBT).
- Sản phẩm dự kiến: Đoạn chương trình hoàn chỉnh giải quyết bài toán đặt ra, đạt kết quả đúng.
- Bước 1 (Chuyển giao): Giáo viên giao bài toán vận dụng (dựa trên Bài tập 20.3 SBT): Tính tổng bình phương các số từ 1 đến 10 và giải thích kết quả khi thay đổi tham số của range().
- Bước 2 (Thực hiện): Học sinh làm việc cá nhân, viết code vào vở hoặc máy tính, kiểm tra lại kết quả chạy.
- Bước 3 (Báo cáo, thảo luận): Học sinh trình bày lời giải, giải thích vì sao khi đổi range(1,11) thành range(11) thì kết quả không đổi (vì bắt đầu từ 0, 0*0 = 0 không làm thay đổi tổng).
- Bước 4 (Kết luận, nhận định): Giáo viên nhận xét ý thức học tập, biểu dương các em học sinh có tinh thần sáng tạo và dặn dò về nhà.
- Trích dẫn học liệu: [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.43]

#### Phiếu học tập phân hóa:
- [Cơ bản | Nhớ/Hiểu]: Điền giá trị bước nhảy vào chỗ trống ___ trong range() để chương trình in ra các số lẻ từ 1 đến n, mỗi số trên một dòng.
Đầu vào: một số nguyên n (n ≥ 0).
Đầu ra: các số lẻ 1, 3, 5, ... không vượt quá n (n = 0 thì không in gì).
- [Đạt chuẩn | Vận dụng]: Viết chương trình nhập số nguyên n (n ≥ 0) và in ra n! = 1 × 2 × ... × n (quy ước 0! = 1), dùng lệnh for.
- [Nâng cao | Phân tích/Sáng tạo]: Chương trình mẫu kiểm tra số nguyên tố bằng cách đếm các ước trong đoạn [2, n-1]. Nó chạy đúng với n = 7, n = 9 nhưng SAI với n = 0 và n = 1 (in "Nguyên tố"). Hãy sửa lại điều kiện để chương trình đúng với mọi n ≥ 0.
Đầu vào: một số nguyên n (n ≥ 0).
Đầu ra: Nguyên tố hoặc Không nguyên tố.

---

## Phương án B

### Bài 20: Câu lệnh lặp For
- Quỹ thời gian mục tiêu: 45 phút (45m_theory)
- Mục tiêu kiến thức: - Hiểu được cấu trúc lặp với số lần biết trước for kết hợp hàm range() trong Python.
- Viết và thực hiện được chương trình sử dụng câu lệnh lặp for (kết hợp rẽ nhánh if) giải các bài toán tính tổng, đếm hoặc kiểm tra.
- Năng lực chung: - Năng lực tự chủ và tự học: Tự lực đọc tài liệu, nghiên cứu ví dụ và rút ra cú pháp lệnh lặp for.
- Năng lực giao tiếp và hợp tác: Thảo luận nhóm hiệu quả khi phân tích các đoạn code ví dụ và trace code.
- Năng lực giải quyết vấn đề và sáng tạo: Vận dụng linh hoạt cấu trúc lặp và rẽ nhánh để giải quyết các bài toán tính toán thực tế.
- Năng lực Tin học: NLa/NLc: Hiểu và sử dụng được cấu trúc lặp với số lần biết trước (for) cùng hàm range() trong Python; phân tích và sửa được lỗi lôgic (off-by-one, sai trường hợp biên) khi lập trình.
- Phẩm chất: - Chăm chỉ: Nghiên cứu tài liệu SGK, tự giác thực hành trace code và luyện tập lập trình.
- Trung thực: Cẩn trọng trong việc kiểm tra kết quả chạy tay và thực nghiệm trên máy tính.
- Trách nhiệm: Hợp tác tốt trong nhóm và hoàn thành đầy đủ các nhiệm vụ học tập.
- Thiết bị dạy học: - Sách giáo khoa Tin học 10 - Kết nối tri thức với cuộc sống (Bài 20).
- Sách bài tập Tin học 10 - Kết nối tri thức với cuộc sống.
- Máy tính, máy chiếu, phòng máy thực hành Python.

#### Tiến trình hoạt động:
##### 1. Khởi động (5 phút)
- Mục tiêu: Xử lý bài toán tính tổng nhiều số, qua đó gợi nhu cầu cần sử dụng cấu trúc lệnh lặp for trong Python.
- Nội dung: Yêu cầu học sinh quan sát bài toán tính tổng các số từ 0 đến 9 hoặc tính tổng từ 1 đến n trong tài liệu [3], [4] và nhận xét nếu viết các phép cộng tuần tự thủ công sẽ rất dài dòng, từ đó dẫn dắt vào câu lệnh lặp for.
- Sản phẩm dự kiến: Học sinh nhận thấy sự cần thiết của câu lệnh lặp để tự động hóa các công việc lặp đi lặp lại nhiều lần với cú pháp ngắn gọn.
- Bước 1 (Chuyển giao): Giáo viên đặt vấn đề: 'Để tính tổng các số từ 1 đến 1000, nếu viết S = 1 + 2 + ... + 1000 thì sẽ rất mất thời gian. Python có hỗ trợ cấu trúc nào giúp thực hiện việc này tự động không?' và dẫn dắt vào bài học.
- Bước 2 (Thực hiện): Học sinh suy nghĩ cá nhân, trao đổi nhanh với bạn bên cạnh để tìm hướng giải quyết.
- Bước 3 (Báo cáo, thảo luận): Một số học sinh phát biểu ý kiến cá nhân về việc dùng vòng lặp.
- Bước 4 (Kết luận, nhận định): Giáo viên nhận xét, dẫn dắt vào Bài 20: Câu lệnh lặp For.
- Trích dẫn học liệu: [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.105]

##### 2. Hình thành kiến thức (20 phút)
- Mục tiêu: Tìm hiểu cấu trúc lặp for và hàm range() qua ví dụ SGK (tính tổng, đếm bội số).
- Nội dung: Học sinh tìm hiểu ngữ liệu trực quan, bảng giá trị của hàm range(), cấu trúc lệnh for, giải quyết các nhiệm vụ 2.1 và 2.2, thảo luận về lỗi lệch 1 đơn vị (off-by-one) và nắm vững kiến thức trọng tâm.
:::figure data/processed/figures/sgk_b20_p0105_fig20_1.png | Nhiệm vụ 2.1 – Tìm hiểu hàm range() và cấu trúc câu lệnh lặp for

Tình huống ngộ nhận & Phản ví dụ – Lỗi lệch 1 đơn vị (off-by-one): dùng range(1, n) khi muốn lặp tới n:
HS viết `for i in range(1, n):` khi đề yêu cầu tính tổng từ `1` đến `n`, khiến giá trị `n` bị bỏ sót.
```python
n = 4
s = 0
for i in range(1, n):
    s = s + i
print(s)
```
Bảng chạy tay 3 bước phát hiện lỗi:
| Bước lặp | Giá trị `i` | Phép tính `s = s + i` | Giá trị `s` sau bước |
| --- | --- | --- | --- |
| 1 | `1` | `0 + 1` | `1` |
| 2 | `2` | `1 + 2` | `3` |
| 3 | `3` | `3 + 3` | `6` (dừng, thiếu `i = 4`!) |
- Sản phẩm dự kiến: Hiểu rõ cú pháp lệnh for, cách hoạt động của hàm range(n) và range(start, stop), biết cách khởi tạo biến tích lũy và tránh lỗi off-by-one.

Khắc phục phản ví dụ: Sửa `range(1, n)` thành `range(1, n + 1)` để biến `i` nhận đủ giá trị `1, 2, 3, 4` (tổng = `10`).

| Biểu thức `range(...)` | Dãy số nguyên sinh ra | Số lần lặp |
| --- | --- | --- |
| `range(5)` | `0, 1, 2, 3, 4` | `5` lần |
| `range(1, 5)` | `1, 2, 3, 4` | `4` lần |
| `range(1, 6)` | `1, 2, 3, 4, 5` | `5` lần |
- Bước 1 (Chuyển giao): Giáo viên yêu cầu học sinh quan sát bảng ngữ liệu và Hình 20.1 trong SGK, sau đó thực hiện các Nhiệm vụ 2.1 và 2.2.
- Bước 2 (Thực hiện): - Nhóm Cơ bản: Đối chiếu sơ đồ Hình 20.1 và viết ra giấy dãy số mà range(1, 5) sinh ra trước khi gõ máy.
- Nhóm Nâng cao: Thử kết hợp for với if để chỉ cộng các số chia hết cho 3 trong đoạn [1, n].
- Cả lớp: Thảo luận trả lời các câu hỏi trong nhiệm vụ 2.1 và 2.2.
- Bước 3 (Báo cáo, thảo luận): Đại diện các nhóm trình bày câu trả lời cho Nhiệm vụ 2.1 và 2.2; phân tích bảng chạy tay về lỗi off-by-one.
- Bước 4 (Kết luận, nhận định): :::board
Kiến thức trọng tâm ghi bảng:
Câu lệnh `for <biến> in range(start, stop): <khối lệnh>` lặp với số lần biết trước; `range(start, stop)` sinh các số nguyên từ `start` đến `stop - 1`.
:::
Giáo viên chuẩn hóa kiến thức trọng tâm lên bảng, tổ chức cho học sinh trả lời 2 câu hỏi Exit Check.
- Trích dẫn học liệu: [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.105]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.106]; [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.105 | Hình: Hình 20.1]

##### 3. Luyện tập (12 phút)
- Mục tiêu: Thực hành trace code và viết lệnh for với 3 phiếu học tập phân hóa (Cơ bản, Đạt chuẩn, Nâng cao).
- Nội dung: Học sinh nhận phiếu học tập phù hợp với năng lực cá nhân để thực hiện: Cơ bản (điền khuyết, trace code), Đạt chuẩn (viết chương trình dùng for và if), Nâng cao (phân tích trường hợp biên, sửa lỗi lôgic).
- Sản phẩm dự kiến: Sản phẩm code hoàn chỉnh và đúng yêu cầu của từng phiếu học tập từ phía học sinh.
- Bước 1 (Chuyển giao): Giáo viên phát 3 loại phiếu học tập (Cơ bản, Đạt chuẩn, Nâng cao) theo tỉ lệ lớp học (30%/50%/20%).
- Bước 2 (Thực hiện): Học sinh độc lập hoặc thảo luận nhóm thực hiện viết code, trace code trên giấy hoặc máy tính theo phiếu học tập được giao.
Kịch bản hỗ trợ phân hóa tại lớp:
- Nhóm Cơ bản (HS nhóm Cơ bản thường quên khởi tạo `s = 0` trước vòng `for` hoặc nhầm `range(n)` đếm từ `1`.): Cho HS đối chiếu sơ đồ Hình 20.1 và viết ra giấy dãy số mà `range(1, 5)` sinh ra trước khi gõ máy.
- Nhóm Nâng cao (hoàn thành sớm): Thử kết hợp `for` với `if` để chỉ cộng các số chia hết cho `3` trong đoạn `[1, n]`.
- Bước 3 (Báo cáo, thảo luận): Học sinh nộp sản phẩm hoặc gọi đại diện lên bảng trình bày lời giải, test thử các test cases.
- Bước 4 (Kết luận, nhận định): Giáo viên nhận xét, chữa bài chi tiết cho từng mức độ và tổng kết các lưu ý khi lập trình với vòng lặp for.
- Trích dẫn học liệu: [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.43]

##### 4. Vận dụng (8 phút)
- Mục tiêu: Vận dụng câu lệnh lặp for kết hợp điều kiện rẽ nhánh if để giải quyết bài toán tính toán thực tế.
- Nội dung: Học sinh giải quyết bài toán tổng hợp tính tổng các số chia hết cho số cho trước trong phạm vi cho phép sử dụng vòng lặp for và câu lệnh điều kiện if.
- Sản phẩm dự kiến: Chương trình Python hoàn chỉnh giải quyết bài toán thực tế.
- Bước 1 (Chuyển giao): Giáo viên giao nhiệm vụ vận dụng: Viết chương trình tính tổng các số chẵn từ 1 đến n (với n nhập từ bàn phím).
- Bước 2 (Thực hiện): Học sinh viết chương trình độc lập trên máy tính.
- Bước 3 (Báo cáo, thảo luận): Học sinh chia sẻ kết quả chạy chương trình với bạn bên cạnh hoặc chiếu màn hình lên bảng.
- Bước 4 (Kết luận, nhận định): Giáo viên đánh giá, tuyên dương các học sinh hoàn thành tốt và dặn dò chuẩn bị bài học tiếp theo.
- Trích dẫn học liệu: [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.106]

#### Phiếu học tập phân hóa:
- [Cơ bản | Nhớ/Hiểu]: Điền giá trị bước nhảy vào chỗ trống ___ trong range() để chương trình in ra các số lẻ từ 1 đến n, mỗi số trên một dòng.
Đầu vào: một số nguyên n (n ≥ 0).
Đầu ra: các số lẻ 1, 3, 5, ... không vượt quá n (n = 0 thì không in gì).
- [Đạt chuẩn | Vận dụng]: Viết chương trình nhập số nguyên n (n ≥ 0) và in ra n! = 1 × 2 × ... × n (quy ước 0! = 1), dùng lệnh for.
- [Nâng cao | Phân tích/Sáng tạo]: Chương trình mẫu kiểm tra số nguyên tố bằng cách đếm các ước trong đoạn [2, n-1]. Nó chạy đúng với n = 7, n = 9 nhưng SAI với n = 0 và n = 1 (in "Nguyên tố"). Hãy chạy thử, phân tích nguyên nhân và sửa lại điều kiện để chương trình đúng với mọi n ≥ 0.
Đầu vào: một số nguyên n (n ≥ 0).
Đầu ra: Nguyên tố hoặc Không nguyên tố.
