# **TÀI LIỆU THIẾT KẾ HỆ THỐNG & TỔNG HỢP BIỂU ĐỒ (SYSTEM DESIGN SPECIFICATION)**

> **Dự án:** Hệ thống hỗ trợ giảng viên thiết kế kế hoạch bài dạy Tin học THPT chuẩn Công văn 5512, kiểm định bài tập tự động và quản lý lớp học trực tuyến.  
> **Hướng dẫn sử dụng:** [HUONG_DAN_SU_DUNG.md](./HUONG_DAN_SU_DUNG.md)

---

## **Mục lục**
1. [Thiết kế Use Case & Luồng Nghiệp vụ](#1-thiết-kế-use-case--luồng-nghiệp-vụ)
   - 1.1. [Biểu đồ Use Case Tổng thể](#11-biểu-đồ-use-case-tổng-thể)
   - 1.2. [Bảng Đặc tả Chi tiết 8 Use Case Nghiệp vụ](#12-bảng-đặc-tả-chi-tiết-8-use-case-nghiệp-vụ)
2. [Kiến trúc Hệ thống Multi-Agent](#2-kiến-trúc-hệ-thống-multi-agent)
   - 2.1. [Biểu đồ Kiến trúc LangGraph + Hybrid RAG + HITL + Guardrails](#21-biểu-đồ-kiến-trúc-langgraph--hybrid-rag--hitl--guardrails)
   - 2.2. [Mô tả Luồng Dữ liệu & Các Module Lõi](#22-mô-tả-luồng-dữ-liệu--các-module-lõi)
3. [Luồng Tuần tự Thực thi Kịch bản (Sequence Diagram)](#3-luồng-tuần-tự-thực-thi-kịch-bản-sequence-diagram)
   - 3.1. [Biểu đồ Tuần tự Kịch bản E2E (Ví dụ Bài 20: Câu lệnh lặp for)](#31-biểu-đồ-tuần-tự-kịch-bản-e2e-ví-dụ-bài-20-câu-lệnh-lặp-for)
   - 3.2. [Quy trình Tự sửa lỗi (Self-Correction Reflection Loop)](#32-quy-trình-tự-sửa-lỗi-self-correction-reflection-loop)
4. [Hợp đồng Dữ liệu & Lớp (Class Diagram & Data Contracts)](#4-hợp-đồng-dữ-liệu--lớp-class-diagram--data-contracts)
   - 4.1. [Biểu đồ Hợp đồng Dữ liệu Pydantic (`src/schemas.py`)](#41-biểu-đồ-hợp-đồng-dữ-liệu-pydantic-srcschemaspy)
   - 4.2. [Đặc tả các Thực thể Dữ liệu Trọng yếu](#42-đặc-tả-các-thực-thể-dữ-liệu-trọng-yếu)
5. [Kiến trúc Cấu trúc Thư mục & Phân tầng Module](#5-kiến-trúc-cấu-trúc-thư-mục--phân-tầng-module)

---

## **1. Thiết kế Use Case & Luồng Nghiệp vụ**

### **1.1. Biểu đồ Use Case Tổng thể**

Biểu đồ mô tả tương tác của 3 nhóm tác nhân chính: **Giáo viên Tin học THPT**, **Nhóm Nghiên cứu / Evaluator**, và **Giáo viên / Chuyên gia chấm mù** với 8 Use Case cốt lõi của hệ thống.

```mermaid
flowchart LR
    GV(["Giáo viên Tin học THPT"])
    EVAL(["Nhóm Nghiên cứu / Evaluator"])
    JUDGE(["Giáo viên / Chuyên gia chấm mù"])

    subgraph System["Hệ thống Multi-Agent Thiết kế Giáo án Tin học 10"]
        UC01["UC-01: Cấu hình lớp học phân hóa và chế độ 45p hoặc 90p"]
        UC02["UC-02: Khởi chạy sinh giáo án và theo dõi Live Trace"]
        UC03["UC-03: Duyệt và chỉnh sửa khung hoạt động HITL"]
        UC04["UC-04: Đối chiếu trích dẫn SGK, YCCĐ và 3 Phiếu học tập"]
        UC05["UC-05: Xuất giáo án chuẩn Công văn 5512 ra file DOCX"]
        UC06["UC-06: Ingest học liệu PDF và chuẩn hóa Taxonomy YCCĐ"]
        UC07["UC-07: Chạy Benchmark 4 mức Ablation và log MLflow"]
        UC08["UC-08: Đánh giá mù Human Eval và đối sánh LLM-as-a-Judge"]
    end

    GV --> UC01
    GV --> UC02
    GV --> UC03
    GV --> UC04
    GV --> UC05

    EVAL --> UC06
    EVAL --> UC07
    JUDGE --> UC08

    UC02 -. "include" .-> UC01
    UC02 -. "include" .-> UC04
    UC03 -. "extend" .-> UC02
    UC05 -. "include" .-> UC04
    UC07 -. "include" .-> UC06
    UC08 -. "extend" .-> UC07
```

---

### **1.2. Bảng Đặc tả Chi tiết 8 Use Case Nghiệp vụ**

| Mã UC | Tên Use Case | Tác nhân | Đầu vào (Input) | Luồng xử lý chính & Xử lý ngoại lệ / Tự sửa lỗi | Đầu ra nghiệm thu (Output) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **UC-01** | Cấu hình lớp học phân hóa & thời lượng | Giáo viên | Chọn Bài (16–29), `scope_mode` (`45p Lý thuyết` / `45p Thực hành` / `90p Trọn bài`), tỷ lệ 3 nhóm (tổng = 100%), cấu hình phòng máy | UI tự cân bằng 3 thanh trượt về 100%, kiểm tra hợp lệ chỉ số bài và ghi chú ngữ cảnh lớp học trước khi gửi API. Nếu tổng khác 100%, nút khởi chạy bị khóa. | `LessonRequest` JSON hợp lệ |
| **UC-02** | Khởi chạy sinh giáo án & theo dõi Live Trace | Giáo viên | `LessonRequest`, `bypass_hitl = False` | Backend mở luồng SSE, chạy song song `Curriculum Retriever` + `Class Profiler`, hội tụ vào `Outline Planner` rồi tạm dừng trước `Detail Designer`. Sau khi nhận duyệt HITL, vòng lặp `Detail Designer <-> Critic` chạy tối đa 3 vòng; nếu AST/Sandbox/Critic báo lỗi, hiển thị thẻ đỏ kèm dòng lỗi và tự động chuyển sang Revision Mode. | Dòng sự kiện SSE thời gian thực & bản nháp hoàn chỉnh |
| **UC-03** | Duyệt & chỉnh sửa khung hoạt động (HITL) | Giáo viên | Khung 4 hoạt động + phân bổ phút đề xuất từ `Outline Planner` | Đồ thị dừng tại Checkpointer (`interrupt_before`); GV sửa trực tiếp tên hoạt động, phân bổ thời lượng hoặc ghi chú sư phạm rồi bấm *"Xác nhận & Sinh chi tiết"*. Nếu GV chỉnh tổng phút lệch chuẩn 45p/90p, UI cảnh báo cân đối lại. | Payload `POST /resume` cập nhật `AgentState` và tiếp tục luồng |
| **UC-04** | Đối chiếu trích dẫn SGK, YCCĐ & 3 Phiếu học tập | Giáo viên | `LessonPlan5512` đã qua kiểm định | Giao diện hiển thị giáo án chuẩn 5512 kèm **Badge trích dẫn nguồn** (`Tên tài liệu, Bài, Mục, Trang`) trên từng hoạt động và 3 tab Phiếu học tập phân hóa (*Cơ bản – Đạt chuẩn – Nâng cao*) với trạng thái `AST PASS` & `Sandbox PASS`. | Giáo án minh bạch nguồn gốc, 0% vượt chương trình |
| **UC-05** | Xuất giáo án `.docx` chuẩn Công văn 5512 | Giáo viên | `thread_id` đã hoàn tất | Gọi `GET /api/lesson/{thread_id}/export`, `docx_exporter.py` đổ dữ liệu vào template chuẩn hành chính Việt Nam (Phần I Mục tiêu 3 thành phần, Phần II Học liệu, Phần III bảng 2 cột đủ 4 bước CV 5512, Phụ lục 3 Phiếu học tập + code monospace). | File `.docx` tải về không lỗi font tiếng Việt & bảng biểu |
| **UC-06** | Ingest học liệu PDF & chuẩn hóa Taxonomy YCCĐ | Nhóm Nghiên cứu | PDF CT GDPT 2018 (TT 32), SGK + SBT/SGV Tin học 10 KNTT | Docling parse giữ bảng biểu & code Python; tách từ tiếng Việt (`pyvi`/`underthesea`) cho BM25, tạo Vector index kèm metadata `bai_so`, xây dựng `data/yccd_taxonomy.json` và đánh giá `Recall@5`, `MRR` trên 30–50 câu truy vấn chuẩn. | Kho chunk sạch, index Hybrid RAG & báo cáo Retrieval |
| **UC-07** | Chạy Benchmark 4 mức Ablation & log MLflow | Nhóm Nghiên cứu | `eval/test_dataset.json` (10–15 bài × nhiều hồ sơ lớp), `bypass_hitl = True` | Chạy tuần tự 4 cấu hình (`B1` Zero-shot, `B2` Single+RAG, `B3` Multi-Agent+LLM Critic thuần, `B4` Full System) trên cùng 1 base LLM (`temperature=0`), log đầy đủ metric & chi phí lên MLflow, chạy `verify_report_metrics.py` đối soát 100%. | Bảng & biểu đồ Ablation chuẩn trên MLflow |
| **UC-08** | Đánh giá mù Human Eval & đối sánh LLM-as-a-Judge | Chuyên gia / GV | 5–6 bộ giáo án mẫu ẩn danh nguồn sinh (`B2` vs `B4`) | 1–2 giáo viên/sinh viên sư phạm Tin học chấm mù theo rubric 5512 & phân hóa Bloom; hệ thống tính hệ số đồng thuận **Cohen's κ / Spearman ρ** giữa người chấm và LLM-as-a-Judge. | Minh chứng độ tin cậy thang đo & phân tích lỗi (Error Analysis) |

---

## **2. Kiến trúc Hệ thống Multi-Agent**

### **2.1. Biểu đồ Kiến trúc LangGraph + Hybrid RAG + HITL + Guardrails**

Kiến trúc điều phối 6 node bằng **LangGraph**, tích hợp cơ chế rẽ nhánh song song, trạm dừng người thẩm định (Human-In-The-Loop) và cụm kiểm định tất định 3 tầng (AST Syllabus Guard + Code Sandbox + Pedagogy Critic).

```mermaid
flowchart TD
    REQ["Đầu vào: LessonRequest (Bài 16-29, scope_mode 45p hoặc 90p, tỷ lệ 3 nhóm)"] --> PAR_START(("Khởi chạy song song"))

    subgraph RAG_PIPE["Nhánh 1: Curriculum Retriever"]
        KB[("Kho PDF: CT GDPT 2018 + SGK + SBT Tin 10")] --> HYB["Hybrid Search: VN-BM25 + Dense + Lọc bai_so <= k"]
        HYB --> RERANK["Cross-Encoder Reranker"]
        RERANK --> GRADE{"Đủ YCCĐ và ngữ cảnh?"}
        GRADE -- "Thiếu" --> REWRITE["Query Rewriter"]
        REWRITE --> HYB
    end

    subgraph PROF_PIPE["Nhánh 2: Class Profiler"]
        PROF["Ánh xạ phân hóa lớp: Thang Bloom + Năng lực NLa-NLc + Khung phút"]
    end

    PAR_START --> KB
    PAR_START --> PROF

    GRADE -- "Đạt" --> OUTLINE["Outline Planner: Sinh khung 4 hoạt động và phân bổ phút"]
    PROF --> OUTLINE

    OUTLINE --> BYPASS{"bypass_hitl == True?"}
    BYPASS -- "False (Chế độ GV)" --> HITL["HITL Checkpointer: Tạm dừng interrupt_before chờ GV sửa hoặc duyệt"]
    HITL --> DESIGNER["Detail & Worksheet Designer: 4 bước CV 5512 + Citations + 3 Phiếu"]
    BYPASS -- "True (Chạy Benchmark)" --> DESIGNER

    DESIGNER --> CRITIC_HUB

    subgraph CRITIC_HUB["Cụm Kiểm định & Phản biện"]
        AST["AST Syllabus Guard: 3 tầng AST Nodes, Built-ins, Methods trên solution_code"]
        SBX["Code Sandbox: Subprocess cô lập, timeout 2s, UTF-8, input() rỗng"]
        LLM_C["Pedagogy & Grounding Critic: Faithfulness, Citation, YCCĐ, 45p/90p, Bloom"]
    end

    CRITIC_HUB --> PASS_GATE{"Đạt tất cả tiêu chí?"}
    PASS_GATE -- "Chưa đạt và iteration < 3" --> REV["Revision Mode: Trả danh sách lỗi theo dòng"]
    REV --> DESIGNER
    PASS_GATE -- "Đạt hoặc iteration == 3" --> EXPORT["DOCX Exporter (CV 5512) + Giao diện Web GV"]
```

---

### **2.2. Mô tả Luồng Dữ liệu & Các Module Lõi**

1. **Khởi chạy Song song (Parallel Branches):**
   - **Nhánh 1 (`Curriculum Retriever`):** Truy hồi tri thức chuẩn từ kho PDF bằng Hybrid Search (**VN-BM25 + Dense Vector**) có lọc metadata `bai_so <= target_bai`. Sau đó qua Cross-Encoder Reranker và Document Grader / Query Rewriter.
   - **Nhánh 2 (`Class Profiler`):** Ánh xạ cấu hình lớp học và thời lượng thành ma trận mục tiêu Bloom, mã năng lực Tin học (`NLa, NLb, NLc`) và phân bổ thời lượng dự kiến.
2. **Hội tụ tại `Outline Planner`:**
   - Tạo khung sườn 4 hoạt động chuẩn 5512 và định hướng 3 phiếu học tập.
3. **Cơ chế HITL (Human-In-The-Loop Checkpointer):**
   - Nếu `bypass_hitl = False`, LangGraph dừng lại tại `interrupt_before`, trả khung hoạt động về UI để giáo viên tùy chỉnh/phê duyệt trước khi bước vào khâu sinh chi tiết (tiết kiệm token).
   - Nếu `bypass_hitl = True`, luồng tự động đi thẳng sang `Detail Designer` để phục vụ chạy benchmark tự động hàng loạt.
4. **Cụm Kiểm định Đa tầng (Critic Hub):**
   - **AST Syllabus Guard (Tất định):** Quét cú pháp `solution_code` trên 3 tầng (AST Node, Built-in, Method) dựa trên `syllabus_rules.json` của Bài 16–29, cấm triệt để cú pháp vượt chương trình.
   - **Code Sandbox (Tất định):** Chạy thực thi `solution_code` với các test cases trong subprocess cô lập (`timeout=2s`, UTF-8, `input()` rỗng).
   - **Pedagogy & Grounding Critic (LLM-based):** Đánh giá độ trung thực (Faithfulness), trích dẫn chính xác, độ phủ YCCĐ, khớp thời lượng 45p/90p và phân hóa Bloom.
5. **Vòng lặp Phản biện & Tự sửa lỗi (Reflection Loop):**
   - Nếu vi phạm bất kỳ tiêu chí nào và số lần lặp `iteration < 3`, hệ thống kích hoạt **Revision Mode** trả lỗi chi tiết theo dòng để `Detail Designer` sửa chữa cục bộ.

---

## **3. Luồng Tuần tự Thực thi Kịch bản (Sequence Diagram)**

### **3.1. Biểu đồ Tuần tự Kịch bản E2E (Ví dụ Bài 20: Câu lệnh lặp `for`)**

Kịch bản thực tế mô phỏng phiên làm việc trọn vẹn: Giáo viên cấu hình Bài 20 (90 phút, tỷ lệ 25/50/25), duyệt khung hoạt động HITL, hệ thống tự phát hiện lỗi vượt chương trình tại Vòng 1 và tự động sửa thành công ở Vòng 2 trước khi xuất bản file `.docx`.

```mermaid
sequenceDiagram
    actor GV as Giao vien THPT
    participant UI as Web UI
    participant API as FastAPI SSE
    participant LG as LangGraph Workflow
    participant RAG as Hybrid RAG + Profiler
    participant DES as Outline & Detail Designer
    participant VER as AST + Sandbox + Critic
    participant EXP as DOCX Exporter

    GV->>UI: Chon Bai 20 (for), 90p, ty le 25/50/25
    UI->>API: POST /api/lesson/start
    API->>LG: Khoi tao StateGraph (thread_id)
    LG->>RAG: Chay song song Retriever (bai_so <= 20) va Profiler
    RAG-->>LG: Tra YCCD, trich dan SGK trang 105-107, Bloom Matrix
    LG->>DES: Outline Planner sinh khung 4 hoat dong (90 phut)
    DES-->>API: SSE stream khung hoat dong
    API-->>UI: Hien thi man hinh duyet HITL (tam dung)

    GV->>UI: Sua thoi luong HD3 va bam Xac nhan
    UI->>API: POST /api/lesson/resume
    API->>LG: Cap nhat AgentState va chay tiep Detail Designer
    LG->>DES: Sinh chi tiet 4 buoc 5512 + 3 Phieu (Draft 1)
    DES->>VER: Gui ban nhap kiem dinh

    Note over VER: Vong 1: AST Guard phat hien ListComp hoac .append() vuot Bai 20
    VER-->>API: SSE The Do (Out-of-Scope tai Dong 4 Phieu Nang cao)
    API-->>UI: Hien thi canh bao loi Live Trace
    VER->>DES: Kich hoat Revision Mode (iteration = 1)

    DES->>VER: Sua lai dung vong for thuan va gui lai (Draft 2)
    Note over VER: Vong 2: AST PASS + Sandbox 100% Test Case PASS + Critic PASS
    VER-->>API: SSE The Xanh (Tat ca kiem dinh dat chuan)
    API-->>UI: Hien thi Giao an 5512, Badge trich dan va 3 Phieu

    GV->>UI: Bam Tai file Word
    UI->>API: GET /api/lesson/{thread_id}/export
    API->>EXP: Render mau hanh chinh CV 5512
    EXP-->>UI: Tra ve file .docx hoan chinh
```

---

### **3.2. Quy trình Tự sửa lỗi (Self-Correction Reflection Loop)**

1. **Giai đoạn phát hiện lỗi (Vòng 1):**
   - `Detail Designer` sinh ra giải thuật có sử dụng cú pháp chưa học ở Bài 20 (ví dụ `[x for x in ...]`, `.append()` hoặc `enumerate()`).
   - `AST Syllabus Guard` phân tích cây cú pháp trừu tượng của `solution_code`, xác định chính xác dòng bị vi phạm và tên cấu trúc vượt chuẩn.
   - Hệ thống phát tín hiệu SSE cảnh báo Thẻ Đỏ lên màn hình Live Trace của người dùng.
2. **Giai đoạn phản hồi sư phạm & sửa đổi (Revision Mode):**
   - `CriticReport` gửi phản hồi dạng cấu trúc chứa: `ast_violations`, `sandbox_failures` và `revision_instructions`.
   - `Detail Designer` nhận chỉ thị, giữ nguyên các phần đã đạt chuẩn và chỉ tạo lại phần mã nguồn thay thế bằng cấu trúc lặp `for` thuần túy hợp lệ.
3. **Giai đoạn nghiệm thu (Vòng 2):**
   - Toàn bộ bài tập vượt qua AST Guard 3 tầng, Sandbox chạy thành công 100% test cases với thời gian thực thi `< 2s`.
   - Hệ thống chuyển sang trạng thái Thẻ Xanh và kích hoạt chức năng xuất file.

---

## **4. Hợp đồng Dữ liệu & Lớp (Class Diagram & Data Contracts)**

### **4.1. Biểu đồ Hợp đồng Dữ liệu Pydantic (`src/schemas.py`)**

Toàn bộ các thực thể trao đổi giữa các Agent và tầng API được chuẩn hóa thành Pydantic Models bất biến (Schema Freeze).

```mermaid
classDiagram
    class LessonRequest {
        +int target_bai
        +str topic_name
        +str scope_mode
        +int target_minutes
        +float basic_ratio
        +float standard_ratio
        +float advanced_ratio
        +str lab_constraints
        +bool bypass_hitl
    }

    class SourceCitation {
        +str doc_name
        +int bai_so
        +str section_title
        +int page_number
        +str quoted_text
    }

    class LessonOutline {
        +str objective_summary
        +List~str~ activity_titles
        +List~int~ activity_minutes
        +List~str~ worksheet_goals
        +bool is_approved
    }

    class Activity5512 {
        +str activity_name
        +int duration_minutes
        +str goal
        +str content
        +str expected_product
        +str step1_transfer
        +str step2_execute
        +str step3_report
        +str step4_conclude
        +List~SourceCitation~ citations
    }

    class TestCase {
        +str stdin_data
        +str expected_stdout
        +bool is_edge_case
    }

    class WorksheetItem {
        +str tier
        +str bloom_level
        +str prompt_text
        +str starter_code
        +str solution_code
        +List~TestCase~ test_cases
    }

    class LessonPlan5512 {
        +str knowledge_goals
        +str general_competencies
        +str cs_competencies
        +str qualities
        +str teaching_materials
        +List~Activity5512~ activities
        +List~WorksheetItem~ worksheets
    }

    class CriticReport {
        +bool is_passed
        +List~str~ ast_violations
        +List~str~ sandbox_failures
        +float faithfulness_score
        +float citation_precision
        +float yccd_coverage
        +float differentiation_score
        +int total_minutes_checked
        +str revision_instructions
    }

    class AgentState {
        +LessonRequest request
        +List~SourceCitation~ retrieved_chunks
        +str bloom_matrix_json
        +LessonOutline outline
        +LessonPlan5512 draft_plan
        +CriticReport critic_report
        +int iteration
    }

    AgentState *-- LessonRequest
    AgentState *-- LessonOutline
    AgentState *-- LessonPlan5512
    AgentState *-- CriticReport
    LessonPlan5512 *-- Activity5512
    LessonPlan5512 *-- WorksheetItem
    Activity5512 o-- SourceCitation
    WorksheetItem *-- TestCase
```

---

### **4.2. Đặc tả các Thực thể Dữ liệu Trọng yếu**

1. **`LessonRequest`:** Đầu vào cấu hình phiên thiết kế, quy định bài học (`target_bai`), chế độ dạy (`scope_mode`: `"45m_theory"`, `"45m_practice"`, `"90m_full"`), tỷ lệ phân hóa 3 tầng (`basic_ratio`, `standard_ratio`, `advanced_ratio` có tổng bằng 1.0) và cờ `bypass_hitl`.
2. **`SourceCitation`:** Định danh trích dẫn học liệu chính xác tới từng trang, mục và đoạn văn trong SGK/SBT (*Tên tài liệu, Bài số, Mục, Trang, Trích đoạn*).
3. **`Activity5512`:** Cấu trúc một hoạt động giảng dạy chuẩn Công văn 5512, bắt buộc phân tách 4 bước tổ chức thực hiện độc lập:
   - `step1_transfer`: Chuyển giao nhiệm vụ
   - `step2_execute`: Thực hiện nhiệm vụ
   - `step3_report`: Báo cáo, thảo luận
   - `step4_conclude`: Kết luận, nhận định
4. **`WorksheetItem`:** Phiếu học tập phân hóa theo Bloom. Tách biệt rõ:
   - `starter_code`: Mã nguồn khung in cho học sinh (có thể có chỗ trống `___`).
   - `solution_code` & `test_cases`: Mã nguồn hoàn chỉnh và bộ dữ liệu kiểm thử dùng riêng cho AST Guard và Code Sandbox.
5. **`CriticReport`:** Kết quả thẩm định đa chiều, bao gồm trạng thái pass/fail, danh sách lỗi vi phạm cú pháp AST, lỗi chạy test case Sandbox, cùng các thang điểm định lượng của LLM Critic.
6. **`AgentState`:** Trạng thái tổng thể được quản lý tập trung và lưu vết qua Checkpointer của LangGraph.

---

## **5. Cấu trúc Thư mục & Phân tầng Module**

```text
NLP_Multi_Agent/
├── .github/
│   └── workflows/
│       ├── ci.yml                  # Tự động kiểm tra lint, bảo mật và pytest
│       └── cd.yml                  # Đóng gói và đẩy Docker image lên GHCR
├── src/                            # Mã nguồn Backend (FastAPI + LangGraph)
│   ├── agents/                     # Tác tử soạn bài, mô phỏng, Critic, AI chat
│   ├── api/                        # Các endpoint REST và SSE streaming
│   ├── classroom/                  # SQLite, tài khoản, lớp học, lịch dạy, chấm bài
│   ├── graph/                      # Luồng LangGraph (duyệt khung và tự sửa)
│   ├── prompts/                    # Bộ prompt tiếng Việt và phiếu mẫu
│   ├── rag/                        # Xử lý PDF và tìm kiếm Hybrid RAG
│   ├── tools/                      # AST Guard, Code Sandbox và đo thang Bloom
│   ├── utils/                      # Kết nối LLM và xuất Word / PDF chuẩn 5512
│   └── schemas.py                  # Mô hình dữ liệu Pydantic dùng chung
├── frontend/                       # Giao diện Web (Giảng viên và Sinh viên)
├── data/                           # Học liệu chuẩn hoá (SGK, SBT, CT 2018, YCCĐ)
├── docs/                           # Hướng dẫn sử dụng, kiến trúc và giáo án mẫu
├── eval/                           # Đánh giá truy hồi và thực nghiệm Ablation
├── tests/                          # Kiểm thử tự động (unit, API, tải 60 SV)
├── scripts/                        # Kiểm tra tĩnh giao diện và an toàn repo
├── Dockerfile                      # Đóng gói môi trường ứng dụng Docker
├── docker-compose.yml              # Chạy local và public (Cloudflare Tunnel)
└── README.md                       # Tài liệu tổng quan dự án
```
