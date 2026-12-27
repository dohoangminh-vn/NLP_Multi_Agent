# Error Analysis – Ablation (google_genai:gemini-3.5-flash-lite)

_Sinh tự động bởi `eval/run_benchmark.py error-analysis`. Mọi con số lấy từ `benchmark_results.json`._

## 1. Cấu trúc vượt phạm vi hay gặp nhất (AST Guard đo trên MỌI cấu hình)

| Cấu hình | Top vi phạm (tầng:tên × số lần) |
|---|---|
| B1 | `builtin:int` ×8, `builtin:input` ×8, `ast_node:ListComp` ×1 |
| B2 | `builtin:int` ×5, `builtin:input` ×5, `method:split` ×2, `ast_node:ListComp` ×2, `ast_node:Assign` ×1 |
| B3 | `builtin:map` ×1 |
| B4 | — |

## 2. Kết quả Sandbox theo trạng thái test case

| Cấu hình | PASS | WRONG_ANSWER | RUNTIME_ERROR | TIMEOUT | SYNTAX_ERROR |
|---|---|---|---|---|---|
| B1 | 155 | 0 | 8 | 0 | 0 |
| B2 | 134 | 1 | 6 | 0 | 0 |
| B3 | 220 | 3 | 0 | 0 | 0 |
| B4 | 226 | 2 | 0 | 0 | 0 |

## 3. Critic tuyên bố ĐẠT nhưng vẫn còn lỗi code (Critic miss)

- **B3**: 4/28 ca Critic báo đạt nhưng kiểm định tất định còn lỗi.
  - `B25_DT_45mTH` (Bài 25): Phiếu Nâng cao – test #1: sai kết quả. Mong đợi: '4\n0 2 4 10' | Nhận được: '3\n0 2 8'
  - `B25_YEU_90` (Bài 25): Phiếu Nâng cao – test #1: sai kết quả. Mong đợi: '4' | Nhận được: '3'
  - `B27_DT_90` (Bài 27): Phiếu Nâng cao – test #3 (biên): sai kết quả. Mong đợi: '' | Nhận được: '5'
  - `B29_YEU_45mTH` (Bài 29): Phiếu Đạt chuẩn – dòng 1: dùng hàm `map()` vượt phạm vi Bài 29 — chưa có trong SGK Bài 16–29.
- **B4**: 0/26 ca Critic báo đạt nhưng kiểm định tất định còn lỗi.

## 4. Số vòng lặp Designer ↔ Critic

| Cấu hình | 1 vòng | 2 vòng | 3 vòng | TB |
|---|---|---|---|---|
| B1 | 28 | 0 | 0 | 1.00 |
| B2 | 28 | 0 | 0 | 1.00 |
| B3 | 26 | 2 | 0 | 1.07 |
| B4 | 22 | 4 | 2 | 1.29 |

## 5. Ca lỗi định dạng / thời lượng / trích dẫn

- **B1**: JSON lỗi 0 ca; lệch thời lượng 0 ca; 0 trích dẫn vượt bài.
- **B2**: JSON lỗi 1 ca (B28_YEU_90); lệch thời lượng 2 ca; 0 trích dẫn vượt bài.
- **B3**: JSON lỗi 0 ca; lệch thời lượng 0 ca; 0 trích dẫn vượt bài.
- **B4**: JSON lỗi 0 ca; lệch thời lượng 0 ca; 0 trích dẫn vượt bài.

## 6. Nhận định (từ đối chiếu trực tiếp dữ liệu chạy thật)

- **Giá trị tách biệt của Neuro-Symbolic (B3 vs B4):** LLM Critic thuần (`B3`) tuyên bố ĐẠT ở 28/28 ca nhưng bỏ sót lỗi code ở **4/28 ca (`critic_miss_rate = 14.3%`)** — gồm 3 ca sai kết quả Sandbox (Bài 25, Bài 27) và 1 ca vượt phạm vi chương trình dùng `map()` ở Bài 29. Ngược lại, `B4` (AST Guard + Sandbox) đạt **`Out-of-Scope = 0.0%`** trên toàn bộ 84 phiếu và **`critic_miss_rate = 0.0%`** (0/26 ca báo đạt còn lỗi), đồng thời nâng `Faithfulness` từ **0.866 → 0.929** và `Citation Precision` từ **0.964 → 0.982**.
- **RAG đơn lẻ chưa đủ (B1 vs B2):** Bổ sung Hybrid RAG ở `B2` đẩy `Faithfulness` từ **0.420 → 0.787** và `Citation Precision` từ **0.143 → 0.857**, nhưng sinh 1 lượt với ngữ cảnh dài lại làm tăng lỗi cấu trúc/code (`Code Pass Rate` giảm từ **91.7% → 81.0%**, 1 ca hỏng JSON `B28_YEU_90`, 2 ca lệch thời lượng). Kiến trúc Multi-Agent + kiểm định (`B3`/`B4`) khắc phục hoàn toàn hiện tượng này (`json_valid = 100%`, `duration_match = 100%`).
- **Phân tích sâu 2 ca duy nhất chưa pass ở B4 (`B25_DT_45mTH` và `B25_YEU_90`):** Kiểm tra trực tiếp mã nguồn `solution_code` cho thấy thuật toán tìm xâu con chồng lấn dùng `str.find()` **hoàn toàn đúng cú pháp và lôgic**; nguyên nhân sai lệch nằm ở **Test Oracle do LLM tự đếm tay sai** (LLM ghi `expected_stdout` cho `'121'` trong `'1212133212143212'` là 4 lần tại vị trí `0 2 4 10`, trong khi thực tế Python kiểm chứng chính xác là 3 lần tại `0 2 8`). Điểm tích cực là `B4` đã chặn không cho xuất trạng thái ĐẠT đối với bộ test sai đáp án, đồng thời mở ra hướng cải tiến rõ ràng: bổ sung bước đối chiếu ngược `expected_stdout` khi Revision Mode phát hiện mâu thuẫn lặp lại.
- **Chi phí thực tế:** Toàn bộ 28 giáo án `B4` trên `gemini-3.5-flash-lite` chỉ tốn **\$0.4261** (~**\$0.015/giáo án**), thời gian trung bình **24.64s/giáo án** (trung bình **1.29 vòng** lặp).

