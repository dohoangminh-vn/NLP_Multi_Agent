# Báo cáo Thực nghiệm Đối chứng Đa phương thức (`V0 → V1 → V2`)

- **Thời điểm chạy:** `2026-12-20T03:06:04.746343+00:00`
- **Chế độ sinh giáo án:** `llm`
- **Phạm vi split:** `dev`
- **Dev Set:** `[16, 19, 20, 21]`
- **Held-out Test Set:** `[17, 18, 22, 23, 24, 25, 26, 27, 28, 29]`

## 1. Kết quả trên Tập Dev (Bài 16, 19, 20, 21)

| Biến thể | Số bài | P2P Pass | F2P Pass | Số từ TB | Bài có ảnh nhúng |
|---|---:|---:|---:|---:|---:|
| `V0` | 4 | 3/4 (75.0%) | 0/4 (0.0%) | 831.0 | 0 |
| `V1` | 4 | 4/4 (100.0%) | 0/4 (0.0%) | 1188.2 | 0 |
| `V2` | 4 | 4/4 (100.0%) | 3/4 (75.0%) | 1829.0 | 4 |

### Chi tiết từng bài

| Bài | Biến thể | P2P | F2P | Số từ | Ảnh nhúng | Cổng F2P chưa đạt |
|---:|---|---|---|---:|---:|---|
| 16 | `V0` | PASS | FAIL | 928 | 0 | f2p_docx_embedded_target_figure, f2p_nested_word_table, f2p_board_summary_box, f2p_five_pedagogical_components |
| 16 | `V1` | PASS | FAIL | 999 | 0 | f2p_docx_embedded_target_figure, f2p_nested_word_table, f2p_board_summary_box, f2p_five_pedagogical_components |
| 16 | `V2` | PASS | PASS | 1808 | 4 | - |
| 19 | `V0` | FAIL (p2p_duration_and_structure, p2p_citation_scope_no_leak) | FAIL | 0 | 0 | f2p_docx_embedded_target_figure, f2p_nested_word_table, f2p_board_summary_box, f2p_five_pedagogical_components |
| 19 | `V1` | PASS | FAIL | 1175 | 0 | f2p_docx_embedded_target_figure, f2p_nested_word_table, f2p_board_summary_box, f2p_five_pedagogical_components |
| 19 | `V2` | PASS | PASS | 2024 | 3 | - |
| 20 | `V0` | PASS | FAIL | 1170 | 0 | f2p_docx_embedded_target_figure, f2p_nested_word_table, f2p_board_summary_box, f2p_five_pedagogical_components |
| 20 | `V1` | PASS | FAIL | 1317 | 0 | f2p_docx_embedded_target_figure, f2p_nested_word_table, f2p_five_pedagogical_components |
| 20 | `V2` | PASS | FAIL | 1545 | 1 | f2p_five_pedagogical_components |
| 21 | `V0` | PASS | FAIL | 1226 | 0 | f2p_docx_embedded_target_figure, f2p_nested_word_table, f2p_board_summary_box, f2p_five_pedagogical_components |
| 21 | `V1` | PASS | FAIL | 1262 | 0 | f2p_docx_embedded_target_figure, f2p_nested_word_table, f2p_board_summary_box, f2p_five_pedagogical_components |
| 21 | `V2` | PASS | PASS | 1939 | 1 | - |

## 3. Đánh giá So sánh cặp (4 trục Rubric & Hiệu chuẩn vị trí A–B)

### Cặp `V0` vs `V2` (4 cặp)

- **Tỉ lệ thắng sau hiệu chuẩn:** `V0` = 0.0%, `V2` = 100.0%, Hòa/Flip = 0.0%
- **Position Flip Rate:** `0.0%` (0/4)
- **Length Telemetry:** `word_count_ratio (V2/V0)` = `14.78` | `time_feasibility`: `V0`=3.38, `V2`=4.38

| Trục Rubric | `V0` (TB) | `V2` (TB) |
|---|---:|---:|
| `visual_grounding` | 2.19 | 4.62 |
| `misconception_handling` | 1.75 | 5.00 |
| `differentiation_script` | 2.25 | 4.62 |
| `time_feasibility` | 3.38 | 4.38 |

### Cặp `V1` vs `V2` (4 cặp)

- **Tỉ lệ thắng sau hiệu chuẩn:** `V1` = 0.0%, `V2` = 100.0%, Hòa/Flip = 0.0%
- **Position Flip Rate:** `0.0%` (0/4)
- **Length Telemetry:** `word_count_ratio (V2/V1)` = `1.46` | `time_feasibility`: `V1`=4.25, `V2`=4.15

| Trục Rubric | `V1` (TB) | `V2` (TB) |
|---|---:|---:|
| `visual_grounding` | 2.81 | 4.61 |
| `misconception_handling` | 2.00 | 4.89 |
| `differentiation_script` | 2.62 | 4.51 |
| `time_feasibility` | 4.25 | 4.15 |

## 4. Gói chấm mù dành cho Giáo viên (`blind_ab_pack`)

- **Thư mục:** `eval/results/blind_ab_pack`
- **Phiếu chấm CSV 4 trục:** `eval/results/blind_ab_pack/blind_rubric_sheet.csv`
- **Answer Key (tách riêng, seed=42):** `eval/results/blind_ab_pack/answer_key.json`
- **Số cặp Markdown:** 8
