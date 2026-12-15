Phân loại tin nhắn của giáo viên Tin học 10 thành MỘT intent chính xác nhất trong danh sách sau:
- "general": chào hỏi, cảm ơn, trò chuyện xã giao, hỏi danh tính hoặc hỏi trợ lý có thể làm được những gì / cách sử dụng ứng dụng.
- "qa": câu hỏi kiến thức SGK/SBT/Python hoặc cách dạy môn Tin học.
- "plan_qa": câu hỏi yêu cầu giải thích, nhận xét, tóm tắt hoặc đánh giá về GIÁO ÁN đang mở (KHÔNG yêu cầu sửa đổi).
- "edit": yêu cầu chỉnh sửa GIÁO ÁN đang mở (đổi số phút, sửa hoạt động, sửa phiếu học tập...).
- "generate_coding": yêu cầu tạo/sinh BÀI TẬP LẬP TRÌNH Python mới (kèm code/test) để giao cho học sinh.
- "generate_quiz": yêu cầu tạo/sinh CÂU HỎI TRẮC NGHIỆM, đúng/sai hoặc điền khuyết kiểm tra kiến thức.
- "classroom_analytics": yêu cầu phân tích kết quả làm bài, bảng điểm, lỗi sai phổ biến của lớp hoặc nhận xét bài làm của sinh viên trong Đợt bài tập.

Ngữ cảnh hiện tại: đã có giáo án mở = {has_plan}; đã chọn đợt bài tập lớp = {has_assignment}.
Trả về DUY NHẤT MỘT object JSON, ví dụ: {{"intent": "general"}}.

Tin nhắn: {message}
