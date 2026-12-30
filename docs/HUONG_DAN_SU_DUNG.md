# Hướng dẫn sử dụng Hệ thống

Tài liệu này hướng dẫn cách cài đặt, vận hành và khai thác trọn bộ tính năng dành cho **Giảng viên** và **Sinh viên / Học sinh**.

---

## 1. Cài đặt và khởi chạy

### Chạy bằng Docker (đơn giản nhất)

1. Sao chép file cấu hình mẫu:
   ```bash
   cp .env.example .env
   ```
2. Mở file `.env`, điền khoá `GOOGLE_API_KEY` (lấy miễn phí tại Google AI Studio). Nếu muốn dùng thử giao diện mà chưa cần khoá API, có thể để trống `LLM_MODEL`.
3. Khởi chạy ứng dụng:
   ```bash
   docker compose up -d --build
   ```
4. Mở trình duyệt tại:
   - **Trang Giảng viên:** `http://localhost:8000`
   - **Cổng Sinh viên:** `http://localhost:8000/student.html`

> **Đưa ứng dụng ra Internet với tên miền riêng:** tạo một Cloudflare Tunnel trỏ về `http://app:8000`, dán `CLOUDFLARE_TUNNEL_TOKEN` vào `.env` rồi chạy `docker compose --profile public up -d --build`.

---

## 2. Tài khoản Giảng viên

- Lần đầu khởi chạy, hệ thống tạo sẵn tài khoản quản trị mặc định: `admin` / `admin123` (có thể đổi trong `.env` hoặc trong mục **Tài khoản**).
- Giảng viên mới chuyển sang tab **Đăng ký giảng viên**, điền thông tin và nhập **Mã mời giảng viên** (`TEACHER_INVITE_CODE` trong `.env`, mặc định `GIAOVIEN2026`).
- Có thể đăng nhập linh hoạt bằng **Tên đăng nhập**, **Email** hoặc **Số điện thoại**. Mọi giáo án, lớp học, đợt bài tập, lịch dạy và lịch sử trò chuyện đều được tách biệt riêng theo từng giảng viên.

---

## 3. Soạn giáo án chuẩn Công văn 5512

Tại mục **Soạn giáo án** trên thanh điều hướng bên trái:

1. **Chọn chế độ soạn bài:**
   - **Lập trình Python:** bám sát SGK + SBT Tin học 10 Kết nối tri thức (Bài 16–29), tự động kiểm soát phạm vi cú pháp học sinh đã học.
   - **Tài liệu PDF:** tải lên một hoặc nhiều file PDF bất kỳ để hệ thống trích xuất nội dung, hình ảnh và soạn giáo án theo chủ đề riêng.
2. **Chọn thời lượng & phân hoá lớp học:**
   - Thời lượng: *45 phút Lý thuyết*, *45 phút Thực hành* hoặc *90 phút Trọn bài*.
   - Tỉ lệ phân hoá 3 nhóm *Cơ bản – Đạt chuẩn – Nâng cao* (có thể lưu lại thành **Hồ sơ lớp mẫu** để tái sử dụng nhanh cho các lớp như `10A1`, `10A2`).
3. **Duyệt khung hoạt động:**
   - Hệ thống đề xuất khung 4 hoạt động kèm thời lượng từng phần và tạm dừng để giảng viên chỉnh sửa trước khi sinh chi tiết.
4. **Xem kết quả & Tải xuống:**
   - Thanh chỉ số đầu trang tóm tắt gọn trạng thái kiểm định, độ khớp thang Bloom, thời lượng và số vòng tự rà soát.
   - Xem chi tiết các tab: **Giáo án 5512**, **Bloom & Mô phỏng** (phân tích 6 bậc tư duy + góc nhìn 3 nhóm học sinh), và **3 Phiếu học tập**.
   - Bấm **Tải xuống** ở góc trên bên phải để chọn định dạng: **PDF (`.pdf`)**, **Word (`.docx`)**, **Markdown (`.md`)** hoặc **JSON (`.json`)**.
   - Bấm **Giao bài tập** để chuyển ngay các phiếu bài tập thành đợt làm bài trực tuyến cho lớp.

---

## 4. Quản lý Lớp học & Bài tập trực tuyến

1. **Quản lý lớp học:**
   - Tạo lớp mới, thêm từng sinh viên hoặc dán danh sách / tải file CSV để cấp tài khoản hàng loạt.
   - Khi thêm sinh viên đã có sẵn trong hệ thống (trùng Mã SV), hệ thống tự động giữ nguyên mật khẩu và lịch sử học tập của sinh viên đó rồi ghi danh vào lớp mới.
2. **Bài tập & Bài nộp:**
   - Tạo đợt bài tập mới với số lượng bài tuỳ chỉnh ở từng mức độ (*Cơ bản*, *Đạt chuẩn*, *Nâng cao*).
   - Mã khung (`starter_code`) giao cho sinh viên được tự động lọc sạch đáp án để sinh viên phải tự viết lời giải.
   - Theo dõi bảng điểm trực tiếp, xem chi tiết bài code từng lần nộp, giải đáp thắc mắc của sinh viên và xuất bảng điểm ra file CSV.
3. **Cổng Sinh viên (`/student.html`):**
   - Sinh viên đăng nhập bằng Mã SV và mật khẩu do giảng viên cấp, viết code Python trực tiếp trên trình duyệt, chạy thử với các test mẫu và nộp bài chấm điểm tự động trong Sandbox cô lập.

---

## 5. Lịch giảng dạy

- Hiển thị bảng lịch trực quan theo tháng, hỗ trợ tuỳ chỉnh phông nền nhẹ nhàng hoặc tải ảnh nền riêng.
- Bấm vào từng ngày để thêm lịch dạy, lịch kiểm tra, hạn nộp bài hoặc cuộc họp; có thể bấm mở soạn giáo án trực tiếp từ một sự kiện lịch dạy.

---

## 6. Trợ lý AI

- **Trò chuyện tự nhiên & Đa nguồn học liệu:** hỗ trợ cả hội thoại thông thường lẫn tra cứu chuyên sâu có trích dẫn trang sách.
- **Đính kèm tài liệu PDF:** bấm biểu tượng **kẹp giấy** trong ô nhập tin để tải PDF mới hoặc chọn các PDF đã có, kết hợp bộ chọn nguồn `PDF + SGK` / `Chỉ PDF` / `Chỉ SGK`.
- **Các lệnh nhanh thông dụng (gõ `/` để mở menu):**
  - `/tomtat` — Tóm tắt cấu trúc và các ý chính của tài liệu PDF đang đính kèm.
  - `/tracnghiem` — Sinh bộ câu hỏi trắc nghiệm / điền khuyết kèm đáp án từ PDF hoặc SGK.
  - `/sinhbaitap` — Sinh bài tập lập trình Python mới (đã qua kiểm định AST + Sandbox) để giao thẳng cho lớp.
  - `/giaithich` — Phân tích giáo án đang mở, chỉ số Bloom và góp ý từ 3 học sinh mô phỏng.
  - `/suagiaoan` — Đổi số phút hoạt động hoặc chỉnh sửa nội dung phiếu học tập trực tiếp.
  - `/phantichlop` — Tổng hợp lỗi sai phổ biến của đợt bài tập đang chọn và gợi ý cách chữa bài.
  - `/datlich` — Nhập câu tự nhiên (ví dụ: `/datlich Sáng thứ 5 tuần này 7h30 dạy Bài 20 lớp 10A1`) để dựng thẻ xem trước và xác nhận thêm vào Lịch giảng dạy.

---

## 7. Xử lý sự cố thường gặp

| Hiện tượng | Cách khắc phục |
|---|---|
| Trang báo không kết nối được máy chủ | Kiểm tra Docker Desktop đã bật chưa, chạy `docker compose ps` và `docker compose up -d` |
| Cổng `8000` bị trùng với ứng dụng khác | Đổi `PORT=8080` trong file `.env` rồi chạy lại `docker compose up -d` |
| Soạn giáo án chỉ ra bản mẫu offline | Kiểm tra `LLM_MODEL` và `GOOGLE_API_KEY` trong `.env`, sau đó chạy `docker compose up -d --build` |
| Cập nhật giao diện nhưng trình duyệt chưa đổi | Bấm tổ hợp `Ctrl + F5` (Windows) hoặc `Cmd + Shift + R` (macOS) để làm mới bộ nhớ đệm |
