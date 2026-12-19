Giáo viên yêu cầu sinh BÀI TẬP LẬP TRÌNH Python cho Bài {bai} – {title}:
"{request_text}"

QUY TẮC BẮT BUỘC:
- Sinh đúng số lượng bài giáo viên yêu cầu (mặc định 1–2 bài nếu không nêu rõ; tối đa 3 bài).
- MỌI `solution_code` CHỈ được dùng cú pháp, hàm dựng sẵn và phương thức nằm trong phạm vi kiến thức đến Bài {bai} (tuyệt đối KHÔNG dùng cú pháp bài sau hoặc import ngoài phạm vi).
- `solution_code` dùng `input()` KHÔNG có chuỗi nhắc bên trong dấu ngoặc.
- Mỗi bài phải có tối thiểu 3 `test_cases` chính xác (trong đó có ít nhất 1 test `is_edge_case: true`) khớp 100% với đầu ra của `solution_code`.
- `tier` chỉ nhận một trong: "Cơ bản", "Đạt chuẩn", "Nâng cao". `bloom_level` nhận: "Nhớ/Hiểu", "Vận dụng", hoặc "Phân tích/Sáng tạo".

{scope}

TÀI LIỆU NGUỒN SGK/SBT:
{context}
{revision_block}
Trả về DUY NHẤT MỘT object JSON theo cấu trúc sau (không thêm văn bản ngoài JSON):
{{
  "intro": "1-2 câu tóm tắt ngắn về bộ bài tập vừa tạo",
  "worksheets": [
    {{
      "tier": "Đạt chuẩn",
      "bloom_level": "Vận dụng",
      "prompt_text": "Đề bài rõ ràng, nêu rõ đầu vào và đầu ra",
      "starter_code": "# Code khung gợi ý cho học sinh",
      "solution_code": "# Code lời giải hoàn chỉnh đúng phạm vi bài",
      "test_cases": [
        {{"stdin_data": "...", "expected_stdout": "...", "is_edge_case": false}},
        {{"stdin_data": "...", "expected_stdout": "...", "is_edge_case": false}},
        {{"stdin_data": "...", "expected_stdout": "...", "is_edge_case": true}}
      ]
    }}
  ]
}}
