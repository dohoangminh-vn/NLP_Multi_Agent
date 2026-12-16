# Multi-Agent soạn giáo án Tin học 10 (Chủ đề F, Bài 16–29)

Hệ thống LangGraph gồm các bước: truy hồi SGK (Hybrid RAG) → phân tích lớp → khung 4 hoạt động → **giáo viên duyệt khung (HITL)** → sinh giáo án theo CV 5512 kèm 3 phiếu phân hóa → kiểm định (AST Guard, Sandbox, Critic), lặp tối đa 3 vòng → xuất file Word.

Kế hoạch chi tiết: [ke_hoach_multi_agent_giao_vien.md](ke_hoach_multi_agent_giao_vien.md) · **Hướng dẫn sử dụng** (giáo viên + nhóm nghiên cứu): [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md).

## Chạy nhanh (v1)

Cần **Python 3.11+** (khuyên dùng Python 3.12).

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                        # điền GOOGLE_API_KEY (hoặc để trống LLM_MODEL để chạy offline)
python -m src.rag.ingest                      # PDF SGK → data/processed (chunk + index)
uvicorn src.api.main:app --port 8000          # tự nạp .env · mở http://localhost:8000
pytest -q
```

* **Chế độ offline:** Để trống `LLM_MODEL` trong `.env` thì khung và giáo án được dựng tất định từ SGK + ngân hàng phiếu đã kiểm định (dùng để dựng UI/demo, **không** dùng báo cáo số liệu).
* **Gọi LLM thật:** Khuyên dùng Google AI Studio (`LLM_PROVIDER=google_genai`, `LLM_MODEL=gemini-3.5-flash-lite` — trung bình ~20–25s/giáo án, 1M context; hoặc `gemini-4-hydrogen`). Ngoài ra hỗ trợ Groq (`LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`, kèm `LLM_MAX_TOKENS=3600` cho gói free 8.000 TPM) và Ollama. Xem mẫu đầy đủ tại [.env.example](.env.example).
* **Đăng nhập & Cổng học sinh:** Trang Giảng viên tại `http://localhost:8000` (mặc định `admin` / `admin123`, tạo lớp & cấp tài khoản học sinh tại tab *Quản lý lớp học*). Cổng Làm bài tập trực tuyến cho học sinh tại `http://localhost:8000/student.html` (chấm code Python tự động bằng AST + Sandbox).
* **Chạy bằng Docker:** `docker compose up --build`. MLflow chạy riêng bằng `docker compose --profile eval up mlflow`.
* **Demo dự phòng không cần mạng:** Nút "Demo offline (mock)" phát lại kịch bản Bài 20 (thẻ đỏ → xanh). Đã ghi sẵn phiên chạy thật với `gemini-3.5-flash-lite` tại `tests/mocks/demo_cache/bai20_real.json` (phát qua `/api/demo/stream?scenario=bai20_real`; ghi mới bằng `python -m src.api.main record --bai 20 --mode 90m_full --name bai20_real`).

## Cấu trúc mã nguồn

```text
multi-agent-cs-lesson-planner/
├── .github/workflows/ci.yml       # (TV1) pytest Schema, AST Guard... trên mọi PR
├── data/
│   ├── raw_pdfs/                  # (TV2) SGK, SBT Tin học 10 KNTT, Thông tư 32/2018 + manifest.json
│   ├── processed/                 # (TV2) chunks.jsonl (corpus 3 nguồn của TV2), sgk_chunks.jsonl, index/, font_maps/
│   ├── review/                    # (TV2) bản SBT đã đối chiếu ảnh, layout SGK
│   ├── ct2018_lesson_mapping.json # (TV2 + TV3) liên kết YCCĐ CT 2018 ↔ bài
│   ├── yccd_taxonomy.json         # (TV2 + TV3) YCCĐ theo TT32 cho Bài 16–29 (có keywords, Bloom, năng lực)
│   └── syllabus_rules.json        # (TV4) Quy ước 3 tầng (AST, Built-ins, Methods) Bài 16–29
├── src/
│   ├── schemas.py                 # (TV1) Pydantic models chung
│   ├── rag/
│   │   ├── ingest.py              # (TV2) Sửa font PDF, parser (pypdf/Docling), tách từ VN, dựng index BM25 + Vector
│   │   └── hybrid_search.py       # (TV2) Hybrid Search (bai_so <= k) + RRF + Reranker
│   ├── tools/
│   │   ├── ast_guard.py           # (TV4) Kiểm định cú pháp 3 tầng trên solution_code
│   │   └── code_sandbox.py        # (TV4) Chạy solution_code với test_cases (UTF-8, 2s) + tổng hợp kiểm định theo phiếu
│   ├── prompts/                   # (TV3) Prompt CV 5512 / Bloom / Revision Mode + worksheet_bank.json (few-shot)
│   ├── agents/
│   │   ├── retriever.py           # (TV2) Node truy xuất + Grader + Query Rewriter
│   │   ├── profiler.py            # (TV3) Node phân tích lớp (45p/90p) & ma trận Bloom
│   │   ├── outline_planner.py     # (TV3) Node sinh khung 4 hoạt động phục vụ HITL
│   │   ├── detail_designer.py     # (TV3) Node sinh chi tiết 5512 + 3 phiếu + Revision Mode
│   │   ├── critic.py              # (TV4) Node kiểm định tổng hợp (AST + Sandbox + kiểm tra tất định + LLM Critic)
│   │   └── chatbot.py             # Trợ lý chat: hỏi đáp SGK có trích dẫn + sửa giáo án (kiểm định lại sau mỗi lần sửa)
│   ├── classroom/                 # Xác thực GV/HS (scrypt), quản lý lớp, lịch dạy, chấm bài tự động (SQLite)
│   ├── graph/workflow.py          # (TV1) StateGraph 6 node, HITL Checkpointer, Reflection Loop
│   ├── utils/
│   │   ├── docx_exporter.py       # (TV3) Xuất file Word theo Phụ lục IV – CV 5512
│   │   └── llm.py                 # Lớp LLM trung lập provider + cross-model judge + retry 429/413 + tự nạp .env
│   └── api/                       # (TV5) FastAPI SSE, HITL resume, xuất DOCX, auth_routes, classroom_routes
├── frontend/                      # (TV5) Web UI GV (Live Trace, Citations, HITL, Chatbot, Lớp học, Lịch) + Cổng HS (student.html)
├── eval/
│   ├── retrieval_queries.json     # (TV2) 60 truy vấn chuẩn (45 SGK + 10 SBT + 5 CT 2018)
│   ├── retrieval_eval.py          # (TV2) Recall@5, Hit@5, MRR; --neural; --build-queries
│   ├── test_dataset.json          # (TV4 + TV2) 14 bài × 2 hồ sơ lớp = 28 ca
│   ├── baselines.py               # (TV4) B1, B2, B3, B4
│   ├── run_benchmark.py           # (TV4) Bộ chấm thống nhất + Ablation + MLflow; human-eval; error-analysis
│   ├── plot_results.py            # Sinh biểu đồ vector Q1 (.pdf + .png) từ eval/results/*.json
│   ├── verify_report_metrics.py   # (TV4) Kiểm toán số liệu báo cáo khớp 100% log
│   └── results/                   # benchmark_results.json, ablation_table.md, error_analysis.md, retrieval_metrics*.json, figures/
├── tests/
│   ├── mocks/                     # (TV1) Mock từng node + luồng SSE mẫu (build_mocks.py), giáo án mẫu Bài 20
│   ├── test_schemas.py            # (TV1) Pydantic contract + Profiler/Outline/Designer
│   ├── test_ast_guard.py          # (TV4) Bắt lỗi 3 tầng vượt chương trình
│   ├── test_sandbox.py            # (TV4) Cô lập, timeout, UTF-8 I/O
│   └── test_*.py                  # critic, rag, workflow, api, docx_exporter, eval, worksheet_bank
├── Dockerfile, docker-compose.yml # (TV5)
├── HUONG_DAN_SU_DUNG.md           # Hướng dẫn sử dụng (giáo viên + nhóm nghiên cứu)
└── README.md
```

Ngoài cây trong kế hoạch, repo chỉ có thêm: file cấu hình (`requirements.txt`, `pyproject.toml`, `.gitignore`, `.dockerignore`), `src/utils/llm.py` (lớp gọi LLM mà mọi agent cùng dùng), và các file test bổ sung trong `tests/`. Khi đẩy lên GitHub, có thể đặt tên repo là `multi-agent-cs-lesson-planner`.

## Ghi chú dữ liệu quan trọng

* **PDF SGK bị lỗi lớp text.** Font Arial/Consolas nhúng thiếu `/ToUnicode`, nên mọi công cụ đọc PDF (kể cả Docling) đều ra chữ rác. Bước 1 của `src/rag/ingest.py` khôi phục bằng cách so khớp hình dạng glyph với font gốc rồi chèn ToUnicode. Bảng ánh xạ đã lưu sẵn ở `data/processed/font_maps/`, nên máy khác không cần cài font. Font còn dùng ký tự ghép `ﬂ`/`ﬁ`, đã được tách lại trong bước làm sạch (nếu không, `float()` sẽ thành `ﬂoat()`).
* **Corpus truy hồi mặc định là corpus của TV2** (`data/processed/chunks.jsonl`, lấy từ branch `viet`): 860 chunk gồm SGK 499, SBT 343, CT 2018 18. Đặt `RAG_CORPUS=sgk` để dùng corpus chỉ-SGK do `ingest.py` tự sinh (179 chunk).
* **Quy ước trang:** dữ liệu TV2 lưu **trang PDF**; nhánh này quy đổi sang **trang in** khi nạp (SGK/SBT: PDF − 1; CT 2018: PDF 983 = trang in 45 theo `ct2018_lesson_mapping.json`), trang PDF gốc giữ ở `pdf_page`. Trích dẫn trên giáo án vì vậy khớp số trang giáo viên thấy trên sách. **TV1 + TV2 cần chốt một quy ước chung trong `src/schemas.py`.**
* `data/yccd_taxonomy.json` là taxonomy YCCĐ theo TT32 của TV2 + TV3. `ingest.py` không ghi đè file này; mục "Sau bài này em sẽ" trích từ SGK được lưu riêng ở `data/processed/sgk_objectives.json` làm dự phòng.
* Retriever lấy SGK của bài mục tiêu làm nguồn chính, cộng thêm tối đa 2 **đề bài tập SBT** và 1 đoạn **YCCĐ CT 2018** của chính bài đó (vẫn lọc cứng `bai_so <= k`).

## Trạng thái hiện tại & Kết quả Thực nghiệm Chính thức (v1)

* Toàn bộ bộ test `pytest` đều đạt (Schema, AST Guard, Code Sandbox kèm dung sai IEEE-754, Critic, RAG, LangGraph HITL, FastAPI SSE, Chatbot, Auth/Classroom, DOCX exporter, Eval, LLM provider) và kiểm tra CI `build_mocks.py` sạch trên cả Linux và Windows.

### 1. Đánh giá Tầng Truy hồi (60 truy vấn: 45 SGK + 10 SBT + 5 CT 2018)

Kết quả từ [eval/results/retrieval_metrics.json](eval/results/retrieval_metrics.json) (lexical) và [eval/results/retrieval_metrics_neural.json](eval/results/retrieval_metrics_neural.json) (neural `intfloat/multilingual-e5-small` + `BAAI/bge-reranker-v2-m3`) trên corpus mặc định TV2 (860 chunks):

| Cấu hình truy hồi (Corpus TV2 – 860 chunks, 60 truy vấn) | Recall@5 ↑ | Hit@5 ↑ | MRR ↑ | Lọt bài sau ↓ |
|---|---:|---:|---:|---:|
| BM25 thuần (không tách từ) | 0.904 | 0.967 | 0.900 | 0 |
| BM25 + `pyvi` | 0.899 | 0.967 | 0.899 | 0 |
| Dense char n-gram (TF-IDF, phi nơ-ron) | 0.887 | 0.950 | 0.872 | 0 |
| Hybrid + Reranker từ vựng | 0.908 | 0.967 | 0.893 | 0 |
| Dense Neural (`intfloat/multilingual-e5-small`) | 0.896 | 0.950 | 0.885 | 0 |
| Hybrid Neural (`pyvi` BM25 + `e5-small` RRF) | 0.926 | 0.983 | 0.906 | 0 |
| **Hybrid Neural + Cross-Encoder (`BAAI/bge-reranker-v2-m3`)** | **0.957** | **1.000** | **0.911** | **0** |

* Phân tách theo nguồn của **Hybrid Neural + Cross-Encoder**: SGK `0.943 / 1.000 / 0.904` (45 q) · SBT `1.000 / 1.000 / 0.950` (10 q) · CT 2018 `1.000 / 1.000 / 0.900` (5 q) — **60/60 truy vấn Hit@5 = 100%, 0% rò rỉ**. Trên corpus chỉ-SGK (179 chunks, 45 q), cấu hình này đạt `0.939 / 0.978 / 0.880`.

![So sánh tầng truy hồi Lexical vs Neural](eval/results/figures/fig2_retrieval_comparison.png)

### 2. Thực nghiệm Ablation B1–B4 (28 ca · Base `gemini-3.5-flash-lite` · Cross-Model Judge `gemini-3.1-flash-lite`)

Chạy đủ 14 bài × 2 hồ sơ lớp = 28 ca (`bypass_hitl=True`, cùng RAG reference cho Judge, log MLflow tại `mlruns/mlflow.db`). Nguồn sự thật: [eval/results/benchmark_results.json](eval/results/benchmark_results.json) và [eval/results/error_analysis.md](eval/results/error_analysis.md).

| Cấu hình | Recall@5 | MRR | Faithfulness | Citation Precision | YCCĐ Coverage | Out-of-Scope Rate | Code Pass Rate | Differentiation | Latency (s) | Tokens/ca | Token Cost (USD) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B1 | – | – | 0.420 | 0.143 | 0.946 | 7.1% | 91.7% | 0.875 | 8.84 | 3,398 | 0.1794 |
| B2 | 0.726 | 1.000 | 0.787 | 0.857 | 0.889 | 9.3% | 81.0% | 0.808 | 11.37 | 4,634 | 0.2022 |
| B3 | 0.726 | 1.000 | 0.866 | 0.964 | 1.000 | 1.2% | 96.4% | 0.942 | 19.93 | 13,835 | 0.3724 |
| B4 | 0.726 | 1.000 | 0.929 | 0.982 | 1.000 | 0.0% | 97.6% | 0.942 | 24.64 | 15,831 | 0.4261 |

* **Đóng góp Neuro-Symbolic (B3 vs B4):** LLM Critic thuần (`B3`) bỏ sót lỗi code với tỷ lệ `[[B3.critic_miss_rate=14.3%]]` (4/28 ca báo ĐẠT nhưng vẫn sót lỗi Sandbox hoặc dùng `map()` vượt chương trình), trong khi `B4` giảm xuống `[[B4.critic_miss_rate=0.0%]]`, `[[B4.out_of_scope_rate=0.0%]]` trên toàn bộ 84 phiếu, `[[B4.code_pass_rate=97.6%]]`, `[[B4.faithfulness=0.929]]`, `[[B4.citation_precision=0.982]]` với tổng chi phí 28 giáo án chỉ `[[B4.token_cost_usd=0.4261]]` USD (~\$0,015/giáo án).

![So sánh Ablation B1–B4](eval/results/figures/fig1_ablation_b1_b4.png)

## Việc còn lại trước bảo vệ cuối kỳ

1. Thu kết quả chấm mù **Human Eval** (đã xuất sẵn 12 giáo án ẩn danh 6 cặp B2 vs B4) rồi chạy `human-eval analyze` tính Cohen's κ / Spearman ρ.
2. Duyệt trực tiếp 2–3 file `.docx` trên Microsoft Word và TV3 đối chiếu lần cuối `data/syllabus_rules.json` với SGV.
3. Ghép báo cáo cuối kỳ (`report/bao_cao.md`), cập nhật số liệu thật vào slide bảo vệ, quay video dự phòng và tổ chức Cross-Module Q&A cả nhóm trước khi merge lên `main`.

## Hợp đồng API & SSE (TV1 ↔ TV5)

Base URL: `http://localhost:8000`. Mọi payload là JSON UTF-8, theo đúng model trong `src/schemas.py`.

### Endpoint

| Method | Path | Body | Trả về |
|---|---|---|---|
| GET | `/api/health` | – | `{"status": "ok", "llm": "<provider:model hoặc offline>"}` |
| GET | `/api/meta` | – | `{"lessons": [{"bai", "title", "sgk_pages"}], "scope_modes": [{"value", "label", "minutes"}]}` |
| POST | `/api/lesson/start` | `LessonRequest` | **SSE stream** |
| POST | `/api/lesson/resume` | `{"thread_id": str, "outline": LessonOutline}` | **SSE stream** (chạy tiếp từ HITL) |
| GET | `/api/lesson/{thread_id}` | – | `{"status", "request", "outline", "plan", "critic_report", "verification", "iteration"}` |
| GET | `/api/lesson/{thread_id}/export` | – | File `.docx` (CV 5512); `thread_id=mock-bai20` xuất giáo án của demo mock |
| GET | `/api/demo/stream?speed=1&scenario=` | – | **SSE** phát lại mock Bài 20, hoặc cache `tests/mocks/demo_cache/<scenario>.json` |
| GET | `/api/demo/list` | – | Danh sách cache demo đã ghi |
| POST | `/api/chat` | `{"message", "target_bai"?, "thread_id"?, "history"?}` | `{"intent": "qa"|"edit", "answer", "mode", "ok", "citations", "changes", "plan", "critic_report", "verification"}`. Hỏi đáp luôn dùng được (chỉ bài ≤ k); sửa giáo án chỉ khi phiên đã xong, và chỉ được áp dụng (lưu vào state, có trong file Word) khi qua kiểm định |

`status` ∈ `running | waiting_hitl | done | error`.

### Sự kiện SSE

Định dạng chuẩn: `event: <type>\ndata: <json>\n\n`. Client dùng `fetch()` + `ReadableStream` (vì là POST). Mỗi node có đúng một cặp `node_start`/`node_end`.

| event | data |
|---|---|
| `session` | `{"thread_id", "llm"}` |
| `node_start` | `{"node", "label"}` |
| `node_end` | `{"node", "label", "summary": {...}}` — xem summary dưới |
| `critic` | `{"iteration", "status": "red"|"green", "ast_violations": [str], "sandbox_failures": [str], "ast_pass", "sandbox_pass", "scores": {"faithfulness", "citation_precision", "yccd_coverage", "differentiation", "total_minutes"}, "gate_failures": [str], "warnings": [str]}` |
| `hitl_required` | `{"thread_id", "outline": LessonOutline, "target_minutes", "profile"}` |
| `final` | `{"thread_id", "plan": LessonPlan5512, "critic_report": CriticReport, "verification": [Verification], "iterations"}` |
| `error` | `{"message"}` |
| `done` | `{}` |

`node` ∈ `retriever | profiler | outline_planner | human_review | detail_designer | critic | export`.

Summary của `node_end`:
- `retriever`: `{"n_chunks", "chunks": [SourceCitation], "rewrites": int}`
- `profiler`: `{"profile": {...}}` (xem `src/agents/profiler.py`)
- `outline_planner`: `{"outline": LessonOutline}`
- `detail_designer`: `{"iteration", "n_activities", "n_worksheets", "revision": bool}`
- `critic`: giống event `critic`
- `export`: `{"ready": true}`

`Verification` (1 phần tử / phiếu, do `verify_plan()` trong `src/tools/code_sandbox.py` sinh ra):
```json
{"tier": "Nâng cao", "worksheet": "Phiếu Nâng cao", "ast_pass": true, "ast_messages": [], "ast_warnings": [],
 "sandbox_pass": true, "n_passed": 3, "total": 3,
 "cases": [{"index": 0, "status": "PASS", "stdin": "...", "expected": "...", "actual": "...", "is_edge_case": false}]}
```

### Luồng UI

1. Cấu hình → `POST /start` → nhận `session`, các `node_*`, rồi `hitl_required` (nếu `bypass_hitl=false`) → stream đóng.
2. GV sửa khung → `POST /resume` → `node_*` của designer/critic (lặp tối đa 3 vòng, mỗi vòng 1 event `critic`) → `final` → `done`. Tổng phút khác 45/90 → 422.
3. Nút tải Word → `GET /export`.

## Guardrails, Critic & Đánh giá (TV4)

### Quy ước phạm vi (`data/syllabus_rules.json` v1.1): có trong SGK thì cho phép

Tập được phép của Bài *k* = hợp các `unlock` của mọi bài ≤ *k*. Quy ước đã đối chiếu với **code thật trong SGK** (sau khi sửa lớp text PDF):

* Mở khóa theo bài:
  * Bài 19 `if`/so sánh/`and-or-not`, `round()` · Bài 20 `for`, `range()` · Bài 21 `while`, `break`, `continue`, `chr()`
  * Bài 22 `list`, `len()`, `del`, `.append()` · Bài 23 `in`, `.insert/.remove/.clear` · Bài 25 `.find/.split/.join`
  * Bài 26 `def/return` + `abs/list/ord/divmod` (Bảng 26.1) · Bài 27 `min()`, `.upper/.lower` · Bài 28 `global`, `.title` · Bài 29 `sum()`
* Không xuất hiện trong code SGK Bài 16–29, nên bị cấm: `try/except`, `lambda`, f-string, phép cắt `[a:b]` (chỉ có từ Bài 31), `max/sorted/enumerate/zip`, mọi `import`.
* **Cảnh báo mềm** (không tính lỗi, `strict=True` thì thành lỗi): `elif` (SGK dùng từ Bài 30), `+=` (SGK không dùng), `pass`.
* `continue` chỉ có trong bảng từ khóa của SGK, nhưng vẫn mở ở Bài 21 theo kế hoạch nhóm.
* `sgk_pages` là **số trang in**. Ví dụ Bài 20: trang 105–107.

→ **TV3 cần xác nhận lại** với SGV. Muốn đổi thì chỉ sửa JSON, không phải sửa code. Kiểm tra nhanh một đoạn code: `python -m src.tools.ast_guard file.py 20`.

### Hợp đồng với các thành viên

**TV1 – `src/graph/workflow.py`**
```python
from src.agents.critic import CriticAgent, CriticConfig
critic = CriticAgent(llm)                       # B4; B3: CriticAgent(llm, CriticConfig.llm_only())
graph.add_node("critic", critic)                # nhận state (dict | AgentState)
# critic trả về {"critic_report": CriticReport, "iteration": iteration + 1}
# Conditional edge: not report.is_passed and iteration < 3 → detail_designer (Revision Mode)
```
`run_benchmark` dựng đồ thị qua `build_graph(llm=..., critic_node=..., retriever=..., checkpointer=None)`. Các tham số được lọc theo chữ ký hàm.

**TV2 – retriever**: factory không tham số `src.agents.retriever:build_benchmark_retriever` trả về object có `.retrieve(request) -> list[SourceCitation]` theo thứ hạng.

**TV3 – Designer (Revision Mode)**: đọc `critic_report.revision_instructions`. Nội dung chia 4 mục: [1] vượt phạm vi (có số dòng và gợi ý thay thế đúng theo bài), [2] Sandbox, [3] cấu trúc/trích dẫn/phân hóa, [4] nhận xét LLM. `solution_code` dùng `input()` **không prompt**. Tier đặt là `Cơ bản` / `Đạt chuẩn` / `Nâng cao`; `bloom_level` là `Nhớ/Hiểu` / `Vận dụng` / `Phân tích/Sáng tạo`.

**TV5 – Live Trace**: `CriticAgent.history[-1].to_trace_event()` trả về `{"status": "red"|"green", ...}`. Tình huống "thẻ đỏ" có sẵn ở `tests/mocks/plan_bai20_violations.json`, "thẻ xanh" ở `tests/mocks/plan_bai20_clean.json`.

### Thiết kế Ablation

| | Sinh giáo án | RAG | Critic trong vòng lặp |
|---|---|---|---|
| B1 | 1 lượt LLM | ✗ | ✗ |
| B2 | 1 lượt LLM | ✓ | ✗ |
| B3 | Đồ thị Multi-Agent | ✓ | LLM (tự soát code) + kiểm tra tất định phút/trích dẫn/Bloom |
| B4 | Đồ thị Multi-Agent | ✓ | **AST + Sandbox** + LLM + kiểm tra tất định |

* B3 và B4 **chỉ khác nhau ở AST + Sandbox**, nên phần chênh lệch đo được là đóng góp của Neuro-Symbolic.
* Cả 4 cấu hình dùng **cùng prompt sinh, cùng mô tả phạm vi cú pháp**, cùng LLM, `temperature=0`, `bypass_hitl=True`.
* **Khi đánh giá**, mọi cấu hình đều được đo bằng cùng AST + Sandbox + Judge (lớp `Evaluator` trong `eval/run_benchmark.py`; định nghĩa từng metric nằm ở comment mục B của file đó, dùng nguyên văn trong báo cáo).
* `critic_miss_rate` = tỉ lệ ca mà Critic báo ĐẠT nhưng vẫn còn lỗi code. Đây là số liệu trả lời trực tiếp câu phản biện số 2.

### Lệnh chạy

```bash
# Chạy chính thức 28 ca (tự nạp .env; dùng JUDGE_LLM_MODEL khác để giảm self-bias)
python -m eval.run_benchmark --configs B1,B2,B3,B4 \
  --retriever src.agents.retriever:build_benchmark_retriever \
  --reference src.agents.retriever:build_benchmark_retriever \
  --graph src.graph.workflow:build_graph \
  --judge-llm src.utils.llm:judge_llm_from_env \
  --price-in 0.30 --price-out 2.50 --tracking-uri sqlite:///mlruns/mlflow.db

python -m eval.run_benchmark error-analysis                            # → eval/results/error_analysis.md
python -m eval.run_benchmark human-eval export --n 6 --configs B2,B4   # gửi pack/ + RUBRIC.md, giữ kín key.json
python -m eval.run_benchmark human-eval analyze --ratings eval/human_eval/ratings_*.csv
python -m eval.retrieval_eval                                          # → eval/results/retrieval_metrics.json (60 truy vấn)
python -m eval.retrieval_eval --neural --out eval/results/retrieval_metrics_neural.json
python -m eval.plot_results                                            # → eval/results/figures/*.pdf & *.png
python -m eval.verify_report_metrics --render-table                    # bảng chuẩn để dán vào báo cáo
python -m eval.verify_report_metrics --doc README.md                   # kiểm toán khớp 100% với log thực nghiệm
```

Trong báo cáo, số liệu nằm ngoài bảng thì đánh dấu theo cú pháp `[[<khoá>=<giá_trị>]]` (ví dụ `[[B4.out_of_scope_rate=0%]]`) để script kiểm toán `verify_report_metrics.py` đối soát tự động.
