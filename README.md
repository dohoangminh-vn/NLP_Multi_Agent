# EduPlan AI — Multi-Agent Thiết Kế Hoạt Động Giảng Dạy Phân Hóa (Tin học 10)

Hệ thống **Multi-Agent (LangGraph)** hỗ trợ giáo viên thiết kế **Kế hoạch bài dạy** bám sát đề cương, giáo trình (SGK/SBT Tin học 10 – Kết nối tri thức, **Chương trình GDPT 2018**) và tối ưu theo **trình độ phân hóa của lớp học** kèm bộ **4 chỉ số thang tư duy Bloom định lượng**, **mô phỏng 3 Student Personas**, **xử lý PDF đa phương thức** và **kiểm định AST 3 tầng + Python Sandbox**.

> **Kiến trúc EduPlan AI v2 (Lean Multi-Agent Workspace):** Tập trung 100% vào bài toán NLP Multi-Agent hỗ trợ giáo viên thiết kế kế hoạch bài dạy và hoạt động giảng dạy phân hóa (đã tinh gọn khỏi các phân hệ LMS ngoài phạm vi như Auth, Quản lý tài khoản SV, Chấm bài nộp SV, Lịch tháng và Cổng sinh viên). Bản CLI siêu gọn cũ được lưu đối chiếu tại `archive/core_minimal.py`.

---

## 1. Kiến trúc Multi-Agent (7 Node + HITL + Reflection Loop)

```text
                ┌─► 1. Multimodal Retriever (SGK + Hình + PDF tải lên) ─┐
START ──────────┤                                                       ├──► 3. Outline Planner
                └─► 2. Class & Bloom Profiler (Vector Bloom + Phút) ────┘          │
                                                                                   ▼
                                                                     4. HITL – Giáo viên duyệt khung
                                                                        (tên HĐ, phút, bậc Bloom)
                                                                                   │
                                                                                   ▼
                                            ┌───────────────────► 5. Detail & Activity Designer
                                            │                       (4 bước B1–B4, ảnh SGK, 3 phiếu + Rubric)
                                            │                                      │
                                            │                                      ▼
                                            │                     6. Classroom Persona Simulator
                                            │                       (mô phỏng 3 Student Personas: Cơ bản/Chuẩn/Nâng cao)
                                            │                                      │
                                            │                                      ▼
                                            │                     7. Neuro-Symbolic Critic
                                            │                       (4 chỉ số Bloom + YCCĐ + AST 3 tầng + Sandbox
                                            │                        + kiểm chứng chéo Test Oracle)
                                            │                                      │
                                            └─────── Chưa đạt & iter < 3 ──────────┤
                                                                                   ▼ Đạt hoặc iter == 3
                                                                     8. Export (DOCX/MD/JSON + SQLite v1/v2)
                                                                                   ▼
                                                                                  END
```

### Bộ 4 chỉ số thang tư duy Bloom (`src/tools/bloom_metrics.py`)

Ánh xạ 6 bậc **Bloom** (*Nhớ – Hiểu – Vận dụng – Phân tích – Đánh giá – Sáng tạo*) ↔ 4 mức **GDPT 2018** (*Nhận biết – Thông hiểu – Vận dụng – Vận dụng cao*):

1. **Target Distribution (`target_distribution`)**: Vector xác suất mục tiêu trên 6 bậc Bloom suy trực tiếp từ tỉ lệ phân hóa lớp (`Cơ bản / Đạt chuẩn / Nâng cao`) và chế độ tiết học (`45m_theory`, `45m_practice`, `90m_full`).
2. **Bloom Alignment (`bloom_alignment`)**: `1 - sqrt(JSD_2(actual || target))` đo độ khớp giữa phân bố thực tế trong giáo án và mục tiêu phân hóa của lớp.
3. **Bloom Coverage (`bloom_coverage`)**: Tỉ lệ bao phủ các bậc Bloom bắt buộc theo Yêu cầu cần đạt (YCCĐ) của bài học.
4. **Bloom Progression & Verb Consistency**: Kiểm định tính tăng tiến nhận thức (`HĐ1 → HĐ4` và `Cơ bản < Đạt chuẩn < Nâng cao`) và đối soát động từ hành động tiếng Việt (chống *"Bloom washing"* — gắn nhãn bậc cao nhưng đề chỉ ghi nhớ/điền khuyết).

---

## 2. Cơ sở học thuật & pháp lý

- **Tham chiếu học thuật:** Taxonomy *Teaching Assistance Agents* (§3: *Curriculum Design* + *Classroom Simulation* + *Multi-Agent Feedback/Critique*) từ **Chu et al., *"LLM Agents for Education: Advances and Applications"*, arXiv:2503.11733v2 (EMNLP 2025 Findings)**.
- **Hiệu lực chương trình (kiểm chứng tháng 12/2026):** **Thông tư 32/2018/TT-BGDĐT** (Chương trình GDPT 2018) **vẫn còn hiệu lực** đối với môn Tin học 10 (các sửa đổi một phần như TT 20/2021, TT 13/2022, TT 17/2025/TT-BGDĐT không bãi bỏ khung Tin học).

---

## 3. Tính năng chính trên Web UI (Modern Education SaaS)

6 màn hình gọn nhẹ (`frontend/`, font `Be Vietnam Pro`, Sidebar thu gọn `248px → 72px`, Toast/Modal thay banner cố định, responsive desktop/tablet/mobile):

1. **Tổng quan (AI-First):** Khung nhập yêu cầu nhanh + 4 chip gợi ý tự điền vào màn *Soạn giáo án*; 4 thẻ KPI thực từ SQLite; lưới *Kế hoạch bài dạy gần đây* và *Tác vụ AI gần đây*.
2. **Soạn giáo án:** Chọn nguồn SGK Bài 16–29 **hoặc** PDF giáo viên tải lên; Donut phân hóa 3 tầng; kiểm tra trùng bài để hỏi tạo **phiên bản v2**; **Live Trace SSE 7 node**; **HITL** chỉnh tên/phút/bậc Bloom; 5 tab kết quả gồm **Phân tích Bloom & YCCĐ** (biểu đồ cột ghép SVG + 3 thẻ Persona) và **3 Phiếu học tập** có công tắc **Xem trước góc nhìn học sinh / Chế độ giáo viên**.
3. **Lịch sử giáo án:** Trang độc lập có tìm kiếm, lọc bài/trạng thái/ngày, nhãn phiên bản (`v1, v2…`), mở lại, xuất `.docx` và xóa có xác nhận.
4. **Kho học liệu & Xử lý PDF:** Drag & Drop tải lên PDF bất kỳ (tự phát hiện lỗi mã font *mojibake*, tách đoạn văn bản/bảng, trích ảnh PNG `≥ 120×80px`, tạo BM25 Index local) + **PDF & SGK Inspector** (xem trực tiếp Text chunks, ảnh SGK, YCCĐ và phạm vi AST mở khóa từng bài).
5. **Hồ sơ lớp học:** Quản lý bộ nhớ cấu hình phân hóa từng lớp kèm biểu đồ xem trước phân bố Bloom mục tiêu 6 bậc.
6. **Trợ lý AI & Trung tâm Hướng dẫn:** Copilot ngữ cảnh (`/hoidap`, `/giaithich`, `/suagiaoan`, `/sinhbaitap`, `/tracnghiem` kèm rubric), hiển thị rõ `Offline Mode` vs `LLM Online`, cùng nút `?` mở hướng dẫn nhanh theo từng trang.

---

## 4. Cài đặt & Chạy nhanh

Yêu cầu **Python 3.10+**.

```powershell
# 1. Cài đặt thư viện trong môi trường ảo
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Cấu hình môi trường (tùy chọn)
copy .env.example .env
# Để trống LLM_MODEL để chạy Offline Mode (Deterministic, $0 API cost).
# Hoặc điền LLM_PROVIDER=google_genai / groq + API key để chạy LLM online.

# 3. Khởi chạy Web UI + FastAPI
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --port 8000
# Mở http://127.0.0.1:8000
```

### Chạy bằng Docker (Tùy chọn / Deploy)

> Lưu ý: Không bắt buộc cài Docker để chạy cục bộ trên máy cá nhân. Khi đóng gói bằng Docker (Linux container), tiến trình Python chạy dưới user non-root `appuser`, `code_sandbox.py` được bật thêm giới hạn `RLIMIT_AS` + `RLIMIT_CPU` của Linux và sử dụng `init: true` để thu dọn tiến trình con sạch sẽ.

```powershell
# Chạy cục bộ (mặc định Offline Mode — Deterministic, $0 API cost nếu để trống LLM_MODEL trong .env)
docker compose up -d --build
# Mở http://127.0.0.1:8000

# Tùy chọn: truyền thêm gói provider ngoài (vd: langchain-ollama)
# $env:EXTRA_PACKAGES="langchain-ollama"
# docker compose up -d --build

# Chạy bản production (image build sẵn + read-only rootfs) kèm Cloudflare Tunnel
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile public up -d
```

- **Dữ liệu bền vững (Named Volumes):** `workspace_data` gắn tại `/app/data/runtime` (lưu `workspace.sqlite` và `CHECKPOINT_DB` nếu bật) và `upload_data` gắn tại `/app/data/uploads` (PDF và hình trích xuất).
- **Bảo mật & phiên HITL:** Chạy mặc định `--workers 1` để phiên LangGraph HITL (`MemorySaver`) luôn nhất quán; cấu hình `CHECKPOINT_DB=/app/data/runtime/checkpoints.sqlite` nếu cần giữ trạng thái HITL qua lần khởi động lại container.

### Chạy bộ kiểm thử tự động (100% Offline, `$0` chi phí)

```powershell
$env:LLM_MODEL=""
.\.venv\Scripts\python.exe -m pytest tests/ -q
```

---

## 5. Phạm vi dữ liệu & Thực nghiệm đối chứng

- **Phạm vi kiểm định sâu:** Chủ đề F – Lập trình Python (**Bài 16–29** SGK Tin học 10 KNTT) có đủ `data/yccd_taxonomy.json`, `data/syllabus_rules.json` (AST 3 tầng), `data/review/lesson_enrichment.json`, `data/processed/chunks_grouped.jsonl`, `data/processed/figure_chunks.jsonl` và 10 ảnh sơ đồ SGK.
- **Mở rộng tổng quát qua Upload PDF:** Các bài khác trong `books/sgk-tin-hoc-10-kntt.pdf` hoặc đề cương PDF bất kỳ chạy ở chế độ `lesson_mode="general"` (tự bỏ qua AST Python/Sandbox, giữ nguyên cấu trúc 4 hoạt động, 4 chỉ số Bloom và trích dẫn nguồn).
- **Thực nghiệm đối chứng (`eval/`):** Đã mở rộng `eval/baselines.py` & `eval/run_benchmark.py` để hỗ trợ cấu hình **`B5`** (thêm `Classroom Persona Simulator`) và tính tự động 4 chỉ số Bloom (`$0` chi phí). Kết quả thực nghiệm online `B1–B4` đã kiểm chứng trước đó vẫn được giữ nguyên tại `eval/results/ablation_table.md`:
  - `B4` (AST + Sandbox + Critic) đạt **Out-of-Scope = 0.0%**, **Code Pass = 97.6%**, **Faithfulness = 0.929**, **Citation Precision = 0.982** (chi phí `$0.4261` cho 28 ca).
  - Do ngân sách hiện tại có hạn, lần cập nhật này **không chạy lại benchmark online B1–B5**; toàn bộ nâng cấp mới được kiểm chứng qua unit/integration test offline và E2E trình duyệt.
