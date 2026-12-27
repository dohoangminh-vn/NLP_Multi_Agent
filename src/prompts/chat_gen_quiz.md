Giáo viên yêu cầu sinh CÂU HỎI TRẮC NGHIỆM / ĐIỀN KHUYẾT cho Bài {bai} – {title}:
"{request_text}"

QUY TẮC BẮT BUỘC:
- Sinh đúng số câu giáo viên yêu cầu (mặc định 4 câu nếu không nêu rõ; tối đa 10 câu).
- Mọi kiến thức và đoạn code minh hoạ CHỈ nằm trong phạm vi đến Bài {bai}, bám sát SGK/SBT Tin học 10 Kết nối tri thức.
- Không có câu hỏi mập mờ hoặc có 2 đáp án đúng.
- Nếu câu hỏi là trắc nghiệm 4 lựa chọn: `kind = "mcq"`, `options` có đúng 4 phương án rõ ràng (`"A. ..."`, `"B. ..."`, `"C. ..."`, `"D. ..."`), `answer` ghi chữ cái đúng (vd `"B"`).
- Nếu câu hỏi là điền khuyết / đọc hiểu code trả lời ngắn: `kind = "fill"`, `options = []`, `answer` ghi đáp án ngắn chính xác.

{scope}

TÀI LIỆU NGUỒN SGK/SBT:
{context}

Trả về DUY NHẤT MỘT object JSON theo cấu trúc sau (không thêm văn bản ngoài JSON):
{{
  "title": "Bộ câu hỏi kiểm tra nhanh Bài {bai}",
  "intro": "1 câu giới thiệu ngắn",
  "questions": [
    {{
      "kind": "mcq",
      "bloom_level": "Nhớ/Hiểu",
      "question": "Nội dung câu hỏi (có thể chứa `code` trong backtick)",
      "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
      "answer": "A",
      "explanation": "Giải thích ngắn gọn dựa trên SGK"
    }}
  ]
}}
