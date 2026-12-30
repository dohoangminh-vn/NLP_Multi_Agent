Giáo viên yêu cầu sinh BỘ CÂU HỎI KIỂM TRA (trắc nghiệm / điền khuyết / tự luận ngắn) từ tài liệu PDF đang đính kèm:
"{request_text}"

TÀI LIỆU PDF ĐANG ĐÍNH KÈM: {pdf_titles}

QUY TẮC BẮT BUỘC:
- Sinh đúng số câu giáo viên yêu cầu (mặc định 4 câu nếu không nêu rõ; tối đa 10 câu).
- Câu hỏi phải bám sát nội dung trong TÀI LIỆU NGUỒN dưới đây, rõ ràng, không mập mờ, không có 2 đáp án đúng.
- Nếu câu hỏi là trắc nghiệm 4 lựa chọn: `kind = "mcq"`, `options` có đúng 4 phương án (`"A. ..."`, `"B. ..."`, `"C. ..."`, `"D. ..."`), `answer` ghi chữ cái đúng (vd `"B"`).
- Nếu câu hỏi là điền khuyết / trả lời ngắn / tự luận ngắn: `kind = "fill"` (hoặc `"essay"`), `options = []`, `answer` ghi đáp án/gợi ý chấm ngắn gọn rõ ràng.
- Ghi rõ `explanation` (giải thích ngắn kèm tham chiếu trang/ý trong tài liệu nếu có).

TÀI LIỆU NGUỒN:
{context}

Trả về DUY NHẤT MỘT object JSON theo cấu trúc sau (không thêm văn bản ngoài JSON):
{{
  "title": "Bộ câu hỏi kiểm tra – {pdf_titles}",
  "intro": "1 câu giới thiệu ngắn",
  "questions": [
    {{
      "kind": "mcq",
      "bloom_level": "Nhớ/Hiểu",
      "question": "Nội dung câu hỏi",
      "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
      "answer": "A",
      "explanation": "Giải thích ngắn gọn dựa trên tài liệu"
    }}
  ]
}}
