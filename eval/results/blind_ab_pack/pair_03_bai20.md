# Phiếu đánh giá mù — pair_03_bai20 (Bài 20, 45 phút)

## Hướng dẫn chấm 4 trục (thang 1–5)
- **visual_grounding**: Trực quan & bám sát học liệu gốc SGK (1-5): nhúng hình ảnh/sơ đồ khối, bảng Markdown gốc và trích dẫn chính xác SGK.
- **misconception_handling**: Xử lý ngộ nhận & phản ví dụ (1-5): có tình huống dễ sai khi lập trình (lỗi biên, lặp vô hạn...) kèm bảng chạy tay/giải thích để HS tự phát hiện.
- **differentiation_script**: Kịch bản điều chỉnh phân hóa tại lớp (1-5): nêu rõ hành động hỗ trợ nhóm Cơ bản và thử thách mở rộng cho nhóm Nâng cao.
- **time_feasibility**: Tính khả thi thời gian & trọng tâm ghi bảng (1-5): vừa vặn quỹ thời gian 45/90 phút, có hộp kiến thức trọng tâm + Exit Check; PHẠT NẶNG nếu viết dài lan man vượt quá thời lượng tiết học.

---

## Phương án A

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

---

## Phương án B

### Bài 20: Câu lệnh lặp For
- Quỹ thời gian mục tiêu: 45 phút (45m_theory)
- Mục tiêu kiến thức: Hiểu và nắm vững cấu trúc lặp với số lần biết trước for kết hợp hàm range() trong Python. Biết cách kết hợp câu lệnh lặp for với rẽ nhánh if để giải quyết các bài toán tính tổng, đếm hoặc kiểm tra.
- Năng lực chung: Năng lực tự chủ và tự học (tự nghiên cứu tài liệu SGK và SBT để tìm hiểu cú pháp lệnh lặp for); Năng lực giao tiếp và hợp tác (thảo luận nhóm trong các hoạt động khám phá và luyện tập trace code).
- Năng lực Tin học: NLa: Sử dụng được câu lệnh lặp với số lần biết trước for và hàm range() trong Python; NLc: Giải quyết được bài toán tính tổng, đếm hoặc kiểm tra thông qua việc kết hợp vòng lặp và câu lệnh điều kiện if.
- Phẩm chất: Chăm chỉ (tích cực thực hành, trace code và làm bài tập trên máy); Cẩn thận, trung thực trong việc kiểm tra kết quả chạy tay và thực thi chương trình.
- Thiết bị dạy học: Sách giáo khoa Tin học 10 (Bộ Kết nối tri thức với cuộc sống), Sách bài tập Tin học 10, máy tính cài đặt môi trường Python, máy chiếu/màn hình tương tác.

#### Tiến trình hoạt động:
##### 1. Khởi động: Xử lý bài toán tính tổng lặp lại để gợi nhu cầu cấu trúc for (5 phút)
- Mục tiêu: Gợi động cơ, tạo nhu cầu sử dụng cấu trúc lặp với số lần biết trước khi phải thực hiện lặp lại một công việc nhiều lần.
- Nội dung: Học sinh quan sát bài toán tính tổng các số từ 1 đến 10 hoặc tính bình phương các số, nhận ra sự bất tiện khi viết tuần tự nhiều câu lệnh và nảy sinh nhu cầu về cấu trúc lặp.
- Sản phẩm dự kiến: Câu trả lời của học sinh về sự cần thiết của câu lệnh lặp giúp ngắn gọn hóa chương trình thay vì viết lặp lại các lệnh print hoặc lệnh gán.
- Bước 1 (Chuyển giao): Giáo viên đặt vấn đề: 'Để tính tổng các bình phương từ 1 đến 10 như bài toán trong SGK, nếu viết tường minh từng phép cộng, chương trình sẽ rất dài. Có cách nào viết ngắn gọn hơn không?'
- Bước 2 (Thực hiện): Học sinh suy nghĩ cá nhân, trao đổi nhanh với bạn bên cạnh về cách viết chương trình ngắn gọn.
- Bước 3 (Báo cáo, thảo luận): Học sinh đại diện phát biểu ý kiến, nêu cảm nhận về sự dài dòng khi không dùng vòng lặp.
- Bước 4 (Kết luận, nhận định): Giáo viên nhận xét, dẫn dắt vào bài học mới: Để giải quyết việc thực hiện lặp đi lặp lại một đoạn lệnh với số lần biết trước một cách hiệu quả, Python cung cấp câu lệnh lặp for kết hợp với hàm range().
- Trích dẫn học liệu: [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.43]

##### 2. Hình thành kiến thức: Cú pháp câu lệnh lặp for và hàm range() trong Python (20 phút)
- Mục tiêu: Hiểu rõ cú pháp câu lệnh lặp for và cách hoạt động của hàm range(n), range(start, stop), ý nghĩa biến chạy trong Python.
- Nội dung: Học sinh nghiên cứu SGK (tr.105), tìm hiểu cú pháp lệnh for, hàm range(), thực hiện các nhiệm vụ thảo luận, trace code và nắm vững kiến thức trọng tâm.
- Sản phẩm dự kiến: Hiểu được cách dùng range(10), range(1, 11), giải thích được kết quả các đoạn code mẫu trong SGK và SBT.
- Bước 1 (Chuyển giao): Giáo viên yêu cầu học sinh đọc SGK trang 105 mục 'Làm quen với lệnh lặp for', quan sát đoạn code trong SBT Bài tập 20.2 và 20.3 để thực hiện các nhiệm vụ.
- Bước 2 (Thực hiện): Học sinh làm việc theo nhóm đôi, thảo luận trả lời câu hỏi cho các nhiệm vụ 2.1 và 2.2.
- Bước 3 (Báo cáo, thảo luận): Đại diện các nhóm trình bày kết quả phân tích đoạn code, các nhóm khác nhận xét bổ sung.
- Bước 4 (Kết luận, nhận định): Giáo viên chuẩn hóa kiến thức, tổng kết qua khối kiến thức trọng tâm và câu hỏi kiểm tra nhanh (Exit Check).
- Trích dẫn học liệu: [SGK Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.105]; [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.43]

##### 3. Luyện tập: Thực hành trace code và viết nhanh câu lệnh lặp for với 3 mức độ (12 phút)
- Mục tiêu: Thực hành trace code qua các bài tập SGK/SBT và làm Phiếu học tập cá nhân tương ứng theo 3 mức độ năng lực.
- Nội dung: Học sinh nhận phiếu học tập (Cơ bản, Đạt chuẩn, Nâng cao) dựa trên phân hóa lớp học, viết code và giải thích kết quả chạy.
- Sản phẩm dự kiến: Bài giải hoàn chỉnh trên Phiếu học tập của học sinh cho từng mức độ.
- Bước 1 (Chuyển giao): Giáo viên phát Phiếu học tập (Cơ bản, Đạt chuẩn, Nâng cao) cho các nhóm học sinh tương ứng với tỉ lệ 30%/50%/20% của lớp.
- Bước 2 (Thực hiện): Học sinh tự lực hoặc thảo luận nhóm giải quyết yêu cầu trên phiếu học tập trong 7 phút.
- Bước 3 (Báo cáo, thảo luận): Học sinh xung phong lên bảng trình bày lời giải hoặc đọc kết quả trace code.
- Bước 4 (Kết luận, nhận định): Giáo viên đánh giá, chữa bài chi tiết và lưu ý các lỗi phổ biến (quên thụt lề, nhầm lẫn cận của range).
- Trích dẫn học liệu: [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.43]

##### 4. Vận dụng: Giải quyết bài toán thực tế kết hợp câu lệnh lặp for và rẽ nhánh if (8 phút)
- Mục tiêu: Vận dụng linh hoạt vòng lặp for và cấu trúc rẽ nhánh if vào bài toán thực tế (ví dụ: bài toán Gà và Chó trong SBT).
- Nội dung: Học sinh phân tích bài toán tìm số gà và số chó khi biết tổng số con và tổng số chân, sử dụng vòng lặp duyệt qua các giá trị số gà và kiểm tra điều kiện chân bằng câu lệnh if.
- Sản phẩm dự kiến: Đoạn chương trình Python hoàn chỉnh giải bài toán Gà và Chó.
- Bước 1 (Chuyển giao): Giáo viên nêu yêu cầu bài toán thực tế: 'Vừa gà vừa chó, bó lại cho tròn, có đúng m con, tròn n chân chẵn. Hãy tìm số gà và số chó'. Yêu cầu học sinh kết hợp for và if để giải.
- Bước 2 (Thực hiện): Học sinh làm việc nhóm, viết chương trình dựa trên gợi ý từ SBT Bài 20.11.
- Bước 3 (Báo cáo, thảo luận): Đại diện nhóm trình bày ý tưởng dùng vòng lặp `for k in range(m + 1)` và câu lệnh điều kiện `if` kiểm tra số chân.
- Bước 4 (Kết luận, nhận định): Giáo viên nhận xét, khen ngợi các nhóm hoàn thành tốt và tổng kết toàn bài học.
- Trích dẫn học liệu: [SBT Tin học 10 - Kết nối tri thức với cuộc sống, Bài 20, tr.113]

#### Phiếu học tập phân hóa:
- [Cơ bản | Nhớ/Hiểu]: Điền giá trị bước nhảy vào chỗ trống ___ trong range() để chương trình in ra các số lẻ từ 1 đến n, mỗi số trên một dòng.
Đầu vào: một số nguyên n (n ≥ 0).
Đầu ra: các số lẻ 1, 3, 5, ... không vượt quá n (n = 0 thì không in gì).
- [Đạt chuẩn | Vận dụng]: Viết chương trình nhập số nguyên n (n ≥ 0) và in ra n! = 1 × 2 × ... × n (quy ước 0! = 1), dùng lệnh for.
Đầu vào: một số nguyên n.
Đầu ra: giá trị n!.
- [Nâng cao | Phân tích/Sáng tạo]: Chương trình mẫu kiểm tra số nguyên tố bằng cách đếm các ước trong đoạn [2, n-1]. Nó chạy đúng với n = 7, n = 9 nhưng SAI với n = 0 và n = 1 (in "Nguyên tố"). Hãy chạy thử, phân tích nguyên nhân và sửa lại điều kiện để chương trình đúng với mọi n ≥ 0.
Đầu vào: một số nguyên n (n ≥ 0).
Đầu ra: Nguyên tố hoặc Không nguyên tố.
