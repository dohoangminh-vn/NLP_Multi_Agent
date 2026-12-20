# Hướng dẫn sử dụng – Hệ thống Multi-Agent soạn giáo án Tin học 10

_Cập nhật: 29/11/2026 · Bản trực tuyến: https://claude.ai/artifact/HmFDafpQB9VaPLo65XmsTL_

## 1. Hệ thống làm gì

Hệ thống giúp giáo viên Tin học soạn một kế hoạch bài dạy cho Bài 16–29 (SGK Tin học 10 – Kết nối tri thức) trong vài phút. Kế hoạch soạn theo Phụ lục IV – Công văn 5512, kèm trích dẫn trang sách và 3 phiếu học tập phân hoá đã được kiểm tra code tự động.

Tài liệu này dành cho hai nhóm người đọc:

- **Giáo viên** (mục 2–7): khởi chạy hệ thống, soạn giáo án, duyệt khung, tải file Word, hỏi đáp và sửa giáo án qua trợ lý chat.
- **Nhóm nghiên cứu** (mục 8): đo chất lượng truy hồi, chạy thực nghiệm Ablation B1–B4, Human Eval và kiểm toán số liệu.

Kết quả của một lần soạn gồm:

- Phần I. Mục tiêu (kiến thức, năng lực chung, năng lực Tin học NLa–NLe, phẩm chất) và Phần II. Thiết bị dạy học, học liệu.
- Phần III. Tiến trình 4 hoạt động (Khởi động – Hình thành kiến thức – Luyện tập – Vận dụng), mỗi hoạt động đủ 4 bước tổ chức thực hiện, tổng thời lượng đúng 45 hoặc 90 phút.
- Trích dẫn nguồn đến từng trang: SGK, Sách bài tập (SBT) và Chương trình GDPT 2018 (Thông tư 32).
- 3 phiếu học tập Cơ bản – Đạt chuẩn – Nâng cao theo thang Bloom. Code lời giải chỉ dùng kiến thức đã học đến bài đó và chạy đúng mọi test.

```mermaid
flowchart LR
    R["Truy hồi học liệu"] --> O["Lập khung<br/>4 hoạt động"]
    P["Phân tích lớp học"] --> O
    O --> H["Giáo viên<br/>duyệt khung"]
    O -. "bỏ qua nếu bật bypass HITL" .-> D
    H --> D["Soạn chi tiết<br/>+ 3 phiếu học tập"]
    D --> K["Kiểm định<br/>AST + Sandbox + Critic"]
    K -- "đạt" --> G["Giáo án CV 5512<br/>+ file Word"]
    K -- "còn lỗi: tự sửa, tối đa 3 vòng" --> D
```

Truy hồi học liệu và phân tích lớp chạy song song. Nếu kiểm định còn lỗi, bước Soạn chi tiết nhận danh sách lỗi và làm lại, tối đa 3 vòng.

## 2. Cài đặt và khởi chạy

Cách nhanh nhất là chạy bằng Docker: một lệnh, không cần cài Python. Sau khi chạy, mở trình duyệt tại **http://localhost:8000**.

### Cách 1 – Docker (khuyên dùng)

1. Cài và mở **Docker Desktop**, chờ biểu tượng cá voi báo đang chạy.
2. Mở Terminal tại thư mục dự án, chạy `docker compose up --build -d app`. Lần đầu mất vài phút để cài thư viện và dựng chỉ mục tài liệu.
3. Mở http://localhost:8000.

Xem nhật ký bằng `docker compose logs -f app`; tắt bằng `docker compose down`.

### Cách 2 – Chạy trực tiếp bằng Python

Cần Python 3.11 trở lên.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.rag.ingest          # dựng chỉ mục tài liệu (chạy 1 lần, ~20 giây)
uvicorn src.api.main:app --port 8000
```

### Chế độ offline và chế độ dùng LLM

Chưa cấu hình LLM thì hệ thống chạy **chế độ offline** (nhãn đầu trang hiện Máy chủ sẵn sàng · LLM: `offline`). Khung bài được dựng từ SGK, còn 3 phiếu lấy từ ngân hàng phiếu đã kiểm định. Chế độ này dùng để làm quen giao diện và demo, không phải giáo án do AI soạn riêng cho lớp.

Muốn AI soạn thật, đặt các biến môi trường dưới đây trước lệnh chạy. Cần cài thêm gói của nhà cung cấp: bỏ dấu `#` ở dòng `langchain-google-genai` (hoặc `langchain-groq`, `langchain-ollama`) trong `requirements.txt`, rồi build lại.

| Biến | Ví dụ | Ý nghĩa |
| --- | --- | --- |
| `LLM_PROVIDER` | `google_genai`, `groq`, `ollama` | Nhà cung cấp mô hình |
| `LLM_MODEL` | `gemini-2.0-flash` | Tên mô hình; để trống = offline |
| `GOOGLE_API_KEY` / `GROQ_API_KEY` | (khoá của bạn) | Khoá truy cập API |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | Máy chạy Ollama (nếu dùng) |
| `RAG_CORPUS` | `tv2` (mặc định) hoặc `sgk` | Kho tài liệu: SGK + SBT + CT 2018, hoặc chỉ SGK |

Ví dụ: `LLM_PROVIDER=google_genai LLM_MODEL=gemini-2.0-flash GOOGLE_API_KEY=... docker compose up --build -d app`.

## 3. Soạn giáo án

Chọn bài, thời lượng và tỉ lệ học sinh ở cột **Cấu hình tiết dạy** bên trái, rồi bấm **Bắt đầu soạn giáo án**. Tiến trình hiện từng bước ở khung **Tiến trình thực thi (Live Trace)** bên phải.

### Cấu hình tiết dạy

1. **Bài học (SGK Tin học 10):** chọn một bài từ Bài 16 đến Bài 29.
2. **Chế độ thời lượng:** *45p Lý thuyết*, *45p Thực hành* hoặc *90p Trọn bài*. Dòng *Thời lượng mục tiêu* tự đổi thành 45 hoặc 90 phút.
3. **Tỉ lệ phân hoá học sinh:** 3 thanh *Cơ bản – Đạt chuẩn – Nâng cao*. Kéo một thanh thì hai thanh còn lại tự cân bằng để tổng luôn là 100%.
4. **Điều kiện phòng máy / ghi chú lớp học:** ví dụ `20 máy cho 40 HS (2 HS/máy)` hoặc `không có máy chiếu`. Hệ thống dựa vào đây để gợi ý cách tổ chức (làm theo cặp, in sẵn code mẫu).
5. **Bỏ qua bước duyệt khung (bypass HITL):** nên để trống để được xem và sửa khung trước khi hệ thống soạn chi tiết.
6. Bấm **Bắt đầu soạn giáo án**. Bấm **Dừng phiên** nếu muốn huỷ giữa chừng.

Tỉ lệ học sinh làm thay đổi phân bổ thời gian. Lớp có từ 45% học sinh Cơ bản trở lên được thêm phút cho Hình thành kiến thức. Lớp có từ 35% học sinh Nâng cao trở lên được thêm phút cho Vận dụng. Tổng vẫn đúng 45 hoặc 90 phút.

### Đọc khung Live Trace

Mỗi bước của hệ thống là một thẻ, chuyển từ *đang chạy* sang *xong*:

| Bước | Việc hệ thống làm |
| --- | --- |
| Truy hồi học liệu | Tìm đoạn SGK, bài tập SBT và yêu cầu cần đạt (CT 2018) của bài; không bao giờ lấy nội dung của bài chưa học |
| Phân tích hồ sơ lớp học | Chuyển tỉ lệ học sinh thành mức Bloom cho 3 phiếu và phân bổ phút cho 4 hoạt động |
| Lập khung hoạt động | Đề xuất tên và số phút của 4 hoạt động, mục tiêu 3 phiếu |
| Giáo viên duyệt khung (HITL) | Tạm dừng chờ thầy/cô duyệt (mục 4) |
| Thiết kế chi tiết | Soạn đủ 4 bước của từng hoạt động, trích dẫn nguồn, 3 phiếu kèm lời giải và test |
| Kiểm định AST + Sandbox + Critic | Kiểm tra code của 3 phiếu và chất lượng sư phạm |

Thẻ kiểm định có hai màu:

- **Thẻ đỏ:** phát hiện lỗi, ví dụ lời giải dùng cú pháp chưa học (*AST Guard – vượt phạm vi chương trình*), code chạy sai test (*Sandbox – test case lỗi*), sai tổng phút hoặc trích dẫn sai trang. Hệ thống tự gửi danh sách lỗi cho bước Thiết kế để sửa và kiểm định lại.
- **Thẻ xanh:** mọi kiểm định đều đạt, giáo án hiện ở khung **Giáo án** phía dưới.

Hệ thống tự sửa tối đa 3 vòng. Nếu sau vòng 3 vẫn còn lỗi, trạng thái ghi *Hoàn tất (còn lỗi)* và các lỗi còn lại được liệt kê để thầy/cô tự xử lý.

## 4. Duyệt khung hoạt động

Trước khi soạn chi tiết, hệ thống dừng lại để thầy/cô duyệt khung 4 hoạt động. Số phút thầy/cô xác nhận ở bước này sẽ được giữ nguyên trong giáo án cuối cùng.

Khi Live Trace báo *Hệ thống tạm dừng*, khung **Duyệt khung hoạt động** hiện ra với nhãn *Chờ duyệt*:

1. Đọc **Tóm tắt mục tiêu bài học**; sửa nếu muốn nhấn mạnh yêu cầu khác.
2. Trong bảng **Các hoạt động và thời lượng**, sửa *Tên hoạt động* và *Phút* của từng hoạt động. Nên giữ tiền tố *Khởi động / Hình thành kiến thức / Luyện tập / Vận dụng* để đúng 4 bước của CV 5512.
3. Theo dõi dòng **Tổng thời lượng** (ví dụ `45 / 45`). Tổng lệch chuẩn thì hệ thống báo thiếu/vượt bao nhiêu phút và khoá nút xác nhận. Số phút phải là số nguyên dương.
4. Sửa **Mục tiêu 3 phiếu học tập phân hoá** nếu cần, ví dụ đổi dạng bài của phiếu Nâng cao.
5. Bấm **Xác nhận & Sinh chi tiết**. Hệ thống chạy tiếp bước Thiết kế chi tiết và Kiểm định.

Sửa nhầm thì bấm **Khôi phục đề xuất** để quay về khung ban đầu. Nếu đã chọn *Bỏ qua bước duyệt khung* ở mục 3, hệ thống dùng thẳng khung đề xuất và không dừng lại.

## 5. Xem giáo án và tải file Word

Khi có thẻ xanh, khung **Giáo án** hiện 4 tab: *Giáo án 5512* và 3 tab phiếu học tập. Bấm **Tải giáo án Word (.docx)** để lấy file nộp hoặc in.

### Tab Giáo án 5512

- **I. Mục tiêu** (kiến thức, năng lực chung, năng lực Tin học, phẩm chất) và **II. Thiết bị dạy học và học liệu**.
- **III. Tiến trình dạy học**: mỗi hoạt động có mục tiêu, nội dung, sản phẩm và bảng 4 bước (Chuyển giao nhiệm vụ – Thực hiện nhiệm vụ – Báo cáo, thảo luận – Kết luận, nhận định).
- Dưới mỗi hoạt động là dòng **Nguồn:** gồm các badge như `📖 SGK, Bài 20, tr.105` hoặc `📖 SBT, Bài 20, tr.42`. Bấm badge để xem tên mục và đoạn trích gốc.

Số trang là **trang in trên sách**, nên thầy/cô mở đúng trang đó trong SGK hoặc SBT để đối chiếu. Riêng Chương trình GDPT 2018 dùng trang in của phần môn Tin học (YCCĐ lớp 10 ở trang 45).

### 3 tab phiếu học tập

| Phiếu | Mức Bloom | Dạng bài |
| --- | --- | --- |
| Cơ bản | Nhớ / Hiểu | Đọc hiểu code, lập bảng giá trị biến, điền vào chỗ trống `___` |
| Đạt chuẩn | Vận dụng | Tự viết chương trình giải bài toán chuẩn SGK |
| Nâng cao | Phân tích / Sáng tạo | Trường hợp biên, tìm và sửa lỗi lôgic |

Mỗi phiếu hiện đề bài, **Code khởi đầu (starter_code)** in cho học sinh, bộ test và hai badge kiểm định:

- **AST PASS:** lời giải chỉ dùng cú pháp đã học đến bài này. Ví dụ Bài 20 chưa được dùng danh sách, `while`, `def` hay `sum()`.
- **Sandbox n/t:** lời giải chạy đúng n trên tổng t test.

Bấm **Hiện đáp án & kết quả Sandbox** để xem lời giải và kết quả từng test (đầu vào, kết quả mong đợi, kết quả thực tế).

### File Word tải về

File có tên dạng `KHBD_Bai20_45m_practice.docx`, trình bày theo Phụ lục IV – CV 5512: khổ A4, Times New Roman 13. Bố cục file:

1. Phần I–III, mỗi hoạt động có bảng 2 cột *Hoạt động của GV – HS | Dự kiến sản phẩm*.
2. **Phụ lục – Phiếu học tập**: mỗi phiếu một trang, chỉ in đề và code khởi đầu, có thể phát thẳng cho học sinh.
3. **Đáp án và hướng dẫn chấm** ở cuối file, dành cho giáo viên: lời giải, bảng test và kết quả kiểm định.

Thầy/cô nên đọc lại và chỉnh sửa file Word trước khi dùng, nhất là phần tổ chức hoạt động cho phù hợp lớp mình.

## 6. Trợ lý chat: hỏi đáp và sửa giáo án

Khung **Trợ lý giáo án** nằm dưới khung Giáo án và làm hai việc: trả lời câu hỏi kiến thức, và sửa giáo án vừa sinh. Trợ lý tự nhận biết tin nhắn là câu hỏi hay yêu cầu sửa. Gõ tin nhắn rồi nhấn **Enter** để gửi (**Shift+Enter** để xuống dòng), hoặc bấm một gợi ý có sẵn.

### Hỏi đáp kiến thức

Hỏi được bất cứ lúc nào, kể cả khi chưa soạn giáo án, ví dụ *“Lệnh range(n) trả lại những giá trị nào?”* hay *“Học sinh hay mắc lỗi gì ở bài này?”*.

- Trợ lý chỉ dùng nội dung từ Bài 16 đến bài đang chọn, không lấy kiến thức của bài chưa học.
- Câu trả lời kèm badge nguồn như `📖 SGK, Bài 20, tr.105` hoặc `📖 SBT, Bài 20, tr.42`; bấm badge để xem đoạn trích gốc.
- Chưa cấu hình LLM (nhãn *Offline* ở góc khung): trợ lý trả về các đoạn trích liên quan nhất, chưa viết thành câu trả lời hoàn chỉnh.

### Sửa giáo án

Dùng được khi phiên đã soạn xong giáo án (có thẻ xanh). Ví dụ:

| Yêu cầu | Kết quả | Cần LLM? |
| --- | --- | --- |
| `tăng Luyện tập lên 25 phút` | Luyện tập = 25 phút, các hoạt động khác tự giảm theo tỉ lệ, tổng vẫn 45 | Không |
| `giảm Khởi động 2 phút`, `đổi Vận dụng thành 6 phút` | Đổi số phút tương tự | Không |
| `Làm phiếu Nâng cao khó hơn`, `Sửa phiếu Cơ bản thành bài đếm số chẵn` | Sửa nội dung, đề, lời giải và test của phiếu | Có |

Sau mỗi lần sửa, hệ thống chạy lại toàn bộ kiểm định AST Guard + Sandbox + Critic:

- **Đạt:** khung Giáo án phía trên được vẽ lại, danh sách thay đổi hiện trong khung chat, và **file Word tải về đã gồm bản sửa**.
- **Không đạt:** giáo án hiện tại **được giữ nguyên**; trợ lý liệt kê lỗi chính để thầy/cô diễn đạt lại yêu cầu. Với yêu cầu sửa nội dung, hệ thống tự sửa thêm 1 vòng trước khi kết luận.
- Mỗi hoạt động giữ tối thiểu 3 phút. Yêu cầu không thực hiện được (ví dụ Luyện tập 44/45 phút) sẽ bị từ chối kèm lý do.

Phiên demo (mock) và phiên đang chờ duyệt khung chỉ hỏi đáp được, chưa sửa được giáo án.

## 7. Demo khi không có mạng hoặc LLM

Nút **Demo offline (mock)** phát lại một phiên mẫu Bài 20 mà không cần LLM hay Internet. Đây là dữ liệu ghi sẵn để minh hoạ, không phải kết quả AI soạn.

Kịch bản mẫu cho thấy hệ thống tự bắt lỗi rồi tự sửa:

1. Dừng ở bước duyệt khung như phiên thật. Khung hiện ghi chú *Chế độ demo*: chỉnh sửa ở đây chỉ để minh hoạ thao tác.
2. **Vòng 1 – thẻ đỏ.** Bản nháp có các lỗi sau:
    - Phiếu Nâng cao dùng list comprehension và `max()`, vượt phạm vi Bài 20.
    - Phiếu Đạt chuẩn dùng f-string và in sai kết quả.
    - Phiếu Cơ bản lệch 1 ở `range`.
    - Tổng thời lượng 50/45 phút, và có một trích dẫn sang Bài 22 chưa học.
3. **Vòng 2 – thẻ xanh.** Bản sửa đạt mọi kiểm định, giáo án hiện ra và tải được file Word.

### Ghi lại một phiên chạy thật cho buổi bảo vệ

Nên ghi sẵn một phiên chạy bằng LLM thật để phòng mất mạng hoặc bị giới hạn lượt gọi API. Cần đã cấu hình LLM như mục 2:

```bash
python -m src.api.main record --bai 20 --mode 90m_full --name bai20_real
# chạy trong Docker: docker compose exec app python -m src.api.main record --bai 20 --name bai20_real
```

Phiên được lưu vào `tests/mocks/demo_cache/bai20_real.json`. Lệnh in số thẻ đỏ; nếu bằng 0 thì phiên đó không có cảnh tự sửa lỗi, nên ghi thêm bài khác (ví dụ Bài 22).

Phát lại qua địa chỉ `http://localhost:8000/api/demo/stream?scenario=bai20_real`; danh sách phiên đã ghi ở `/api/demo/list`. Hiện nút **Demo offline (mock)** trên giao diện chỉ phát kịch bản mẫu, chưa có ô chọn phiên đã ghi.

## 8. Dành cho nhóm nghiên cứu: chạy đánh giá

Mọi lệnh chạy từ thư mục gốc dự án và ghi kết quả vào `eval/results/`. File JSON trong đó là nguồn sự thật cho mọi con số trong báo cáo.

| Việc | Lệnh | Kết quả |
| --- | --- | --- |
| Đo truy hồi (Recall@5, Hit@5, MRR), so sánh kho chỉ SGK với kho SGK + SBT + CT 2018 | `python -m eval.retrieval_eval` | `retrieval_metrics.json` |
| Chạy Ablation B1–B4 (cần LLM thật) | `python -m eval.run_benchmark --configs B1,B2,B3,B4 --retriever src.agents.retriever:build_benchmark_retriever --graph src.graph.workflow:build_graph` | `benchmark_results.json`, `ablation_table.md`, log MLflow |
| Phân tích lỗi | `python -m eval.run_benchmark error-analysis` | `error_analysis.md` |
| Xuất gói chấm mù B2 vs B4 | `python -m eval.run_benchmark human-eval export --n 6 --configs B2,B4` | `eval/human_eval/pack/`, `RUBRIC.md`, `ratings_template.csv`, `key.json` |
| Tính độ đồng thuận người chấm vs LLM | `python -m eval.run_benchmark human-eval analyze --ratings eval/human_eval/ratings_*.csv` | `human_eval_agreement.json` (Cohen's κ, Spearman ρ) |
| In bảng số liệu chuẩn để dán vào báo cáo | `python -m eval.verify_report_metrics --render-table` | bảng Markdown |
| Kiểm toán báo cáo và slide | `python -m eval.verify_report_metrics --doc bao_cao.md --doc slide.pptx` | PASS/FAIL từng con số |

### Ablation B1–B4

- **B1:** một lượt LLM, không truy hồi.
- **B2:** một lượt LLM có truy hồi.
- **B3:** đồ thị nhiều tác tử, Critic chỉ dùng LLM (tắt AST Guard và Sandbox).
- **B4:** hệ thống đầy đủ.

Cả 4 cấu hình phải chạy cùng một mô hình, `temperature=0`, cùng `eval/test_dataset.json` (28 ca = 14 bài × 2 hồ sơ lớp). Nên chấm bằng mô hình khác mô hình sinh, qua tuỳ chọn `--judge-llm`, để giảm thiên vị. Thêm `--price-in` / `--price-out` (USD trên 1 triệu token) để tính chi phí. Chạy thử với `--limit 3` trước khi chạy đủ.

### Quy trình Human Eval

1. Xuất gói chấm mù: các giáo án được đánh mã `ITEM_01`, `ITEM_02`… và không ghi cấu hình nào sinh ra.
2. Gửi thư mục `pack/`, `RUBRIC.md` và `ratings_template.csv` cho người chấm. **Giữ kín `key.json`.**
3. Người chấm điền điểm 1–5 cho 5 tiêu chí (faithfulness, citation, yccd, timing, differentiation), mỗi người một file CSV với `rater_id` riêng.
4. Chạy lệnh `human-eval analyze` để tính độ đồng thuận.

### Kiểm toán số liệu

Script tự đọc bảng có cột đầu là `B1`…`B4` trong file `.md`, `.docx`, `.pptx`. Con số nằm ngoài bảng thì đánh dấu theo dạng `[[B4.code_pass_rate=100%]]`. Script trả mã 0 khi mọi con số khớp, mã 1 khi có sai lệch.

## 9. Xử lý sự cố

Phần lớn sự cố do máy chủ chưa chạy hoặc số liệu nhập chưa hợp lệ. Xem nhật ký bằng `docker compose logs -f app` để biết lỗi cụ thể.

| Hiện tượng | Nguyên nhân | Cách xử lý |
| --- | --- | --- |
| Trang không mở, hoặc báo *Không kết nối được máy chủ* | Máy chủ chưa chạy | `docker compose up -d app`, kiểm tra bằng `docker compose ps` |
| `Cannot connect to the Docker daemon` | Docker Desktop chưa bật | Mở Docker Desktop, chờ khoảng 10 giây rồi chạy lại lệnh |
| Cổng 8000 đã bị dùng | Chương trình khác chiếm cổng | Đổi `ports` trong `docker-compose.yml` thành `"8080:8000"` rồi mở http://localhost:8080 |
| Nút **Bắt đầu soạn giáo án** bị khoá | Tổng tỉ lệ 3 nhóm khác 100% | Kéo lại một thanh trượt |
| Nút **Xác nhận & Sinh chi tiết** bị khoá | Tổng phút khác 45/90, hoặc có ô phút không phải số nguyên dương | Cân đối lại phút theo thông báo thiếu/vượt |
| Đã đặt biến LLM mà nhãn vẫn ghi `offline` | `LLM_MODEL` trống, hoặc chưa build lại container | Kiểm tra biến, chạy `docker compose up --build -d app` |
| Container không khởi động sau khi bật LLM | Thiếu gói `langchain-<nhà cung cấp>` | Bỏ dấu `#` ở dòng tương ứng trong `requirements.txt`, build lại |
| Live Trace báo lỗi hoặc *Kết thúc bất thường* | Mạng chập chờn, hoặc LLM giới hạn lượt gọi | Chạy lại sau vài phút; khi cần trình diễn thì dùng mục 7 |
| Trạng thái *Hoàn tất (còn lỗi)* | Sau 3 vòng tự sửa vẫn còn lỗi | Đọc danh sách lỗi, sửa khung ở mục 4 rồi soạn lại, hoặc sửa tay trong file Word |
| Số trang trích dẫn lệch 1 so với trình xem PDF | Hệ thống dùng trang in trên sách, còn trình xem PDF đếm từ bìa | Tra theo số trang in ở chân trang sách (trang PDF = trang in + 1) |
| `python -m src.rag.ingest` báo thiếu file PDF | Chưa có `data/raw_pdfs/sgk-tin-hoc-10-kntt.pdf` | `git pull` để lấy đủ dữ liệu |
| Sửa code mà giao diện không đổi | Container vẫn chạy image cũ | `docker compose up --build -d app`, rồi tải lại trang |

## 10. Giới hạn và câu hỏi thường gặp

Hệ thống là bản thử nghiệm chạy trên máy cá nhân. Giáo viên cần đọc lại giáo án trước khi dùng.

### Giới hạn hiện tại

- Chỉ hỗ trợ Chủ đề F, Bài 16–29, Tin học 10 bộ Kết nối tri thức.
- Phiên soạn chỉ lưu trong bộ nhớ máy chủ: khởi động lại là mất. Hãy tải file Word trước khi tắt.
- Sau khi sinh, giáo án chỉ sửa được trên web qua trợ lý chat (mục 6). Khi chưa cấu hình LLM, trợ lý chỉ sửa được số phút; các thay đổi khác hãy sửa trong file Word.
- Chế độ offline không soạn riêng cho lớp, và không dùng để báo cáo số liệu thực nghiệm.
- Sandbox chạy code trên máy chủ để phát hiện lỗi vô ý, không phải hàng rào chống mã độc. Không mở hệ thống ra Internet công khai.
- Quy ước cú pháp theo từng bài (`data/syllabus_rules.json`) và YCCĐ (`data/yccd_taxonomy.json`) do nhóm đối chiếu từ SGK và Thông tư 32. Cần giáo viên bộ môn xác nhận lại với sách giáo viên.
- Chưa có số liệu Ablation B1–B4: cần chạy bằng LLM thật (mục 8).

### Câu hỏi thường gặp

**Vì sao lời giải không dùng `sum()`, `max()`, f-string hay danh sách ở Bài 20?** Học sinh chưa học các câu lệnh đó ở Bài 20. Hệ thống chỉ cho phép những gì SGK đã dạy đến bài đang soạn; ví dụ danh sách từ Bài 22, `def` từ Bài 26, `sum()` từ Bài 29.

**Vì sao có cảnh báo về `elif` hoặc `+=` mà phiếu vẫn đạt?** SGK Bài 16–29 không dùng hai cách viết này, nên hệ thống chỉ nhắc chứ không tính là lỗi.

**Vì sao `input()` trong lời giải không có câu nhắc như `input("Nhập n: ")`?** Để máy so đúng kết quả in ra với test. Khi dạy, thầy/cô có thể thêm câu nhắc vào code khởi đầu.

**Giao diện có bị ảnh hưởng nếu dữ liệu chứa mã HTML không?** Không. Mọi nội dung từ máy chủ được hiển thị dạng văn bản thuần.

**Muốn chỉ dùng SGK làm tài liệu nguồn thì sao?** Đặt `RAG_CORPUS=sgk` trước lệnh chạy (mục 2).
