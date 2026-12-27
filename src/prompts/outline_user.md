Bài {bai} – {topic} (Tin học 10), chế độ {scope_mode}, TỔNG ĐÚNG {minutes} phút.

Hồ sơ lớp, phân bố Bloom mục tiêu và khung phút đề xuất:
{profile}

Yêu cầu cần đạt (YCCĐ) của bài:
{yccd}

Ngữ cảnh học liệu (RAG retrieval):
{context}

Hãy hoàn thiện khung 4 hoạt động bám sát bài học và tối ưu theo phân bố Bloom mục tiêu của lớp (tên hoạt động nêu rõ nội dung chính; bậc Bloom tăng tiến hợp lý từ Khởi động → Vận dụng; 3 mục tiêu phiếu theo Bloom Cơ bản → Đạt chuẩn → Nâng cao). Giữ ĐÚNG 4 hoạt động, tổng activity_minutes = {minutes}.

Khung gốc (JSON):
{skeleton}

Trả về JSON cùng cấu trúc: {{"objective_summary": str, "activity_titles": [4 str], "activity_minutes": [4 int], "activity_bloom_levels": [[str], ...], "activity_yccd_ids": [[str], ...], "worksheet_goals": [3 str]}}
