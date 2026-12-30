# Trợ lý Soạn Giáo án & Quản lý Lớp học Tin học 10

Ứng dụng web hỗ trợ giảng viên Tin học THPT soạn kế hoạch bài dạy chuẩn **Công văn 5512**, kiểm định bài tập lập trình Python tự động, quản lý lớp học – bài tập trực tuyến cho học sinh và trò chuyện với Trợ lý AI trên cả học liệu SGK lẫn tài liệu PDF riêng.

**Trải nghiệm trực tuyến:**
- **Cổng Giảng viên:** https://gv.uetfaceaccess.id.vn/
- **Cổng Sinh viên:** https://sv.uetfaceaccess.id.vn/

---

## Tính năng chính

- **Soạn giáo án chuẩn Công văn 5512 (SGK & Tài liệu PDF):**
  - Chế độ **Lập trình Python** (Bài 16–29, bộ *Tin học 10 – Kết nối tri thức*) kèm trích dẫn chính xác đến từng trang sách (SGK, SBT, Chương trình GDPT 2018).
  - Chế độ **Tài liệu PDF / Tổng quát**: tải trực tiếp file PDF của giảng viên để trích xuất văn bản, bảng biểu, hình minh hoạ và sinh giáo án 45 hoặc 90 phút.
  - Hỗ trợ lưu **Hồ sơ phân hoá lớp học** (Cơ bản / Đạt chuẩn / Nâng cao), bước **Duyệt khung hoạt động** trước khi sinh chi tiết, và tải xuống 4 định dạng: **PDF (`.pdf`)**, **Word (`.docx`)**, **Markdown (`.md`)**, **JSON (`.json`)**.
- **Kiểm định tự động & Mô phỏng sư phạm:**
  - **AST Guard + Code Sandbox:** đảm bảo code lời giải trong phiếu học tập không dùng cú pháp vượt bài học và chạy đúng 100% bộ test.
  - **Đo lường Thang tư duy Bloom (6 bậc) & Mô phỏng 3 nhóm học sinh:** đánh giá độ khớp mục tiêu, độ tăng tiến tư duy và dự báo điểm nghẽn của học sinh trước khi lên lớp.
- **Trợ lý AI đa năng (Streaming thời gian thực):**
  - Trò chuyện tự nhiên, đính kèm trực tiếp tài liệu PDF trong khung chat (`Chỉ PDF` / `PDF + SGK` / `Chỉ SGK`).
  - Hỗ trợ các lệnh nhanh: `/tomtat` (tóm tắt PDF), `/tracnghiem` (tạo câu hỏi từ PDF/SGK), `/sinhbaitap` (sinh bài tập code kèm kiểm định để giao lớp), `/giaithich` & `/suagiaoan` (phân tích và chỉnh sửa giáo án), `/phantichlop` (thống kê lỗi bài nộp), `/datlich` (tạo thẻ xác nhận sự kiện vào lịch giảng dạy).
- **Quản lý Lớp học, Lịch giảng dạy & Cổng Sinh viên:**
  - Tài khoản riêng cho từng giảng viên, lịch sử giáo án lưu bền vững trên SQLite, bảng lịch giảng dạy trực quan theo tháng.
  - Nhập danh sách sinh viên từ CSV, giao đợt bài tập với số lượng bài tuỳ chỉnh theo từng mức độ, và chấm code Python trực tuyến tại **Cổng Sinh viên** (`/student.html`).

---

## Khởi chạy nhanh

### Cách 1: Chạy bằng Docker (Khuyên dùng)

```bash
cp .env.example .env
# Mở file .env và điền GOOGLE_API_KEY (hoặc để trống LLM_MODEL nếu muốn chạy thử offline)

docker compose up -d --build
```

- **Trang Giảng viên:** `http://localhost:8000` (tài khoản mặc định: `admin` / `admin123`)
- **Cổng Sinh viên:** `http://localhost:8000/student.html`
- **Triển khai ra tên miền riêng qua Cloudflare Tunnel:** điền `CLOUDFLARE_TUNNEL_TOKEN` vào `.env` rồi chạy:
  ```bash
  docker compose --profile public up -d --build
  ```

### Cách 2: Chạy trực tiếp bằng Python (3.11+)

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
uvicorn src.api.main:app --reload --port 8000
```

---

## Cấu trúc thư mục

```text
.
├── src/
│   ├── agents/          # Các tác tử xử lý: truy xuất học liệu, phân tích lớp, lập khung,
│   │                    # soạn chi tiết, mô phỏng học sinh, kiểm định Critic và Chatbot
│   ├── api/             # FastAPI endpoints (SSE streaming, xác thực, lớp học, xuất file)
│   ├── classroom/       # Lưu trữ SQLite, quản lý tài khoản GV/SV, lịch dạy và chấm bài
│   ├── graph/           # Luồng phối hợp LangGraph có bước duyệt khung và vòng lặp tự sửa
│   ├── prompts/         # Hệ thống prompt tiếng Việt và ngân hàng phiếu học tập mẫu
│   ├── rag/             # Xử lý PDF tải lên, sửa lỗi font SGK và tìm kiếm Hybrid RAG
│   ├── tools/           # Kiểm định cú pháp AST 3 tầng, Code Sandbox và đo thang Bloom
│   ├── utils/           # Kết nối LLM đa nhà cung cấp và bộ xuất file Word / PDF chuẩn 5512
│   └── schemas.py       # Mô hình dữ liệu Pydantic dùng chung toàn hệ thống
├── frontend/            # Giao diện web Giảng viên (index.html) và Cổng Sinh viên (student.html)
├── data/                # Kho học liệu SGK/SBT/CT 2018 đã chuẩn hoá, quy tắc cú pháp & YCCĐ
├── eval/                # Bộ benchmark đánh giá chất lượng truy hồi và thực nghiệm Ablation
├── tests/               # Hệ thống kiểm thử tự động (unit, integration, tải 60 sinh viên)
├── scripts/             # Kịch bản kiểm tra tĩnh giao diện và an toàn kho mã (CI)
├── docs/                # Hướng dẫn sử dụng chi tiết, sơ đồ kiến trúc và giáo án mẫu
└── slides/              # Slide thuyết trình dự án
```

---

## Tóm tắt kết quả đánh giá

### 1. Chất lượng truy hồi học liệu (60 truy vấn chuẩn: SGK + SBT + CT 2018)

| Cấu hình truy hồi (860 đoạn học liệu) | Recall@5 | Hit@5 | MRR | Tỉ lệ lọt bài chưa học |
|---|---:|---:|---:|---:|
| BM25 cơ bản | 0.904 | 0.967 | 0.900 | 0% |
| Dense Neural (`multilingual-e5-small`) | 0.896 | 0.950 | 0.885 | 0% |
| Hybrid Neural (`pyvi` BM25 + `e5-small` RRF) | 0.926 | 0.983 | 0.906 | 0% |
| **Hybrid Neural + Cross-Encoder (`bge-reranker-v2-m3`)** | **0.957** | **1.000** | **0.911** | **0%** |

### 2. Thực nghiệm Ablation trên 28 kịch bản soạn giáo án

| Cấu hình | Mô tả | Faithfulness | Citation Precision | YCCĐ Coverage | Vi phạm phạm vi | Code chạy đạt | Thời gian TB |
|---|---|---:|---:|---:|---:|---:|---:|
| **B1** | 1 lượt LLM, không tra cứu học liệu | 0.420 | 0.143 | 0.946 | 7.1% | 91.7% | 8.8s |
| **B2** | 1 lượt LLM + Hybrid RAG | 0.787 | 0.857 | 0.889 | 9.3% | 81.0% | 11.4s |
| **B3** | Multi-Agent + RAG + LLM Critic (không AST/Sandbox) | 0.866 | 0.964 | 1.000 | 1.2% | 96.4% | 19.9s |
| **B4** | **Hệ thống đầy đủ (Multi-Agent + AST Guard + Sandbox)** | **0.929** | **0.982** | **1.000** | **0.0%** | **97.6%** | **24.6s** |

Chi tiết biểu đồ và nhật ký thực nghiệm nằm trong thư mục [eval/results/](eval/results/).

---

## Kiểm thử & Tài liệu bổ sung

- **Chạy kiểm tra giao diện & an toàn repo:** `python scripts/ci_frontend_check.py`
- **Chạy bộ kiểm thử tự động:** `pytest -q`
- **Hướng dẫn sử dụng chi tiết:** [docs/HUONG_DAN_SU_DUNG.md](docs/HUONG_DAN_SU_DUNG.md)
- **Kiến trúc hệ thống & sơ đồ luồng dữ liệu:** [docs/KIEN_TRUC_HE_THONG.md](docs/KIEN_TRUC_HE_THONG.md)
