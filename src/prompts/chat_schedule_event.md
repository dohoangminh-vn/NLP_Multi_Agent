Bạn cần bóc tách yêu cầu ĐẶT LỊCH GIẢNG DẠY / SỰ KIỆN của giảng viên thành JSON cấu trúc để hiển thị thẻ xem trước cho giảng viên xác nhận.

THỜI GIAN HIỆN TẠI:
- Hôm nay: {today_iso} ({today_weekday})

DANH SÁCH LỚP HỌC HIỆN CÓ CỦA GIẢNG VIÊN:
{classes_list}

YÊU CẦU CỦA GIẢNG VIÊN:
"{message}"

QUY TẮC:
- Tính chính xác `event_date` dạng `YYYY-MM-DD` dựa vào ngày hôm nay ({today_iso}, {today_weekday}). Ví dụ: "thứ 5 tuần này", "ngày mai", "thứ 2 tuần sau".
- `start_time` và `end_time` dạng `HH:MM` (24h). Nếu chỉ nói "sáng" không rõ giờ thì gợi ý `"07:30"`–`"09:00"`; "chiều" thì `"13:30"`–`"15:00"`; nếu nói 1 giờ bắt đầu (vd `7h30`) thì mặc định `end_time` sau 45 phút (hoặc 90 phút nếu nhắc 2 tiết).
- `event_type`: chọn 1 trong `"teaching"` (Tiết dạy), `"exam"` (Kiểm tra/Thi), `"deadline"` (Hạn nộp), `"meeting"` (Họp/Khác).
- `class_id` & `class_name`: nếu tên lớp khớp với danh sách lớp hiện có thì điền đúng `class_id` và `class_name`; nếu không khớp để `class_id: null` và giữ `class_name` người dùng nêu (hoặc `""`).
- `target_bai`: số nguyên 16–29 nếu người dùng nhắc đến bài học cụ thể, ngược lại `null`.
- `is_highlighted`: `true` nếu là kiểm tra/thi/hạn nộp hoặc người dùng nhấn mạnh quan trọng.

Trả về DUY NHẤT MỘT object JSON hợp lệ:
{{
  "title": "Tiêu đề sự kiện gọn rõ",
  "event_date": "YYYY-MM-DD",
  "start_time": "HH:MM",
  "end_time": "HH:MM",
  "event_type": "teaching",
  "class_id": null,
  "class_name": "",
  "target_bai": null,
  "location": "",
  "notes": "",
  "is_highlighted": false,
  "summary": "1 câu xác nhận ngắn thân thiện để giảng viên kiểm tra lại thẻ bên dưới"
}}
