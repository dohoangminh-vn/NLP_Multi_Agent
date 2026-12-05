# Đánh giá tầng truy hồi tuần 2

### Rà soát hạng đầu của Hybrid trước khi cải tiến

Trang được gắn nhãn đứng đầu ở 29/42 truy vấn. Bảng dưới ghi đủ 13 trường hợp còn lại. Hạng tính theo chunk và nhãn tính theo trang. Nhận xét dựa trên nội dung chunk trả về và chunk dùng làm nhãn, chưa được giáo viên thẩm định.

| Truy vấn | Hạng trang nhãn | Trang nhãn SGK | Trang đầu | Nhận xét |
| --- | ---: | ---: | --- | --- |
| q17_bai_tap | 2 | 92 | SBT 38 | Bài đổi giá trị hai biến có liên quan đến lệnh gán. |
| q19_ly_thuyet | 2 | 102 | SGK 104 | Đoạn đầu giải thích khối lệnh if, câu hỏi nhấn vào toán tử lôgic. |
| q19_vi_du | 7 | 103 | SGK 102 | Đoạn mở bài đứng trên ví dụ dự đoán giá trị biến lôgic. |
| q20_bai_tap | 2 | 106 | SGK 102 | Mở bài if của Bài 19 đứng trên bài tập for. |
| q23_vi_du | 2 | 116 | SGK 102 | Mở bài if của Bài 19 đứng trên ví dụ về danh sách. |
| q24_vi_du | 4 | 121 | SGK 120 | Cả hai đoạn cùng nói về xâu. Chunk nhãn chỉ minh họa xâu rỗng. |
| q25_vi_du | 2 | 124 | SGK 125 | Trang đầu nhắc trực tiếp split và join mà truy vấn yêu cầu. |
| q26_ly_thuyet | 5 | 128 | SGK 129 | Trang đầu giải thích hàm thiết kế sẵn, phù hợp để xét thêm. |
| q26_vi_du | 4 | 128 | SGK 129 | Trang đầu nêu int và print làm ví dụ. |
| q26_bai_tap | 4 | 128 | SGK 129 | Trang đầu giải thích bảng, còn trang nhãn yêu cầu học sinh quan sát bảng. |
| q28_ly_thuyet | 3 | 137 | SBT 59 | Trang đầu là câu trắc nghiệm về phạm vi biến. |
| q28_vi_du | 10 | 138 | SBT 59 | Chunk nhãn là một mảnh câu ngắn, cần đọc cả trang để xác nhận ví dụ. |
| q28_bai_tap | 2 | 137 | SBT 59 | Câu trắc nghiệm ở trang đầu đúng chủ đề và dạng bài tập. |

Giữ các nhãn hiện tại để so sánh các lần chạy. Để xét thêm trang đúng, người chấm cần xem truy vấn và các trang ứng viên đã trộn thứ tự, đánh giá cả chủ đề lẫn dạng học liệu.

Chạy ngày 2026-12-04 trên 860 chunk từ CT GDPT 2018, SGK và SBT Tin học 10 KNTT. Tập đánh giá gồm 42 truy vấn, ba truy vấn cho mỗi bài 16–29. Mỗi truy vấn có nhãn nguồn, bài, trang và `source_chunk_id` được kiểm tra với `data/processed/chunks.jsonl` trước khi đo.

| Cấu hình | Recall@5 | MRR@20 |
| --- | ---: | ---: |
| BM25 với tách từ tiếng Việt | 0,7619 | 0,6276 |
| Dense | 0,8571 | 0,5908 |
| Hybrid + Cross-Encoder | 0,9524 | 0,7982 |
| Hybrid ưu tiên bài được nêu rõ | 0,9762 | 0,8288 |
| Hybrid ưu tiên bài, lấy 40 ứng viên mỗi nhánh và giữ 20 sau RRF, chỉ dùng Cross-Encoder | 0,9286 | 0,8370 |
| Cùng 20 ứng viên, chỉ xếp theo khớp từ và cụm hai từ | 1,0000 | 0,7845 |
| Cùng 20 ứng viên, kết hợp thứ hạng từ vựng và Cross-Encoder | 0,9524 | 0,8520 |
| Hybrid + Cross-Encoder có thêm bài, mục và loại nội dung | 0,9762 | 0,7411 |

Đã sửa lỗi mất dấu trong tiền tố của 42 truy vấn và giữ nguyên nhãn nguồn. Với bản truy vấn cũ, Hybrid đạt MRR@20 = 0,6689. Sau khi sửa, thử nghiệm thêm metadata vào đầu vào Cross-Encoder làm giảm MRR@20 so với chỉ chấm nguyên văn đoạn. Cấu hình mặc định tiếp tục dùng nguyên văn.

Recall@5 là tỷ lệ trang nguồn được gắn nhãn xuất hiện trong năm chunk đầu, tính mỗi trang một lần. MRR@20 là trung bình nghịch đảo thứ hạng của trang đúng xuất hiện đầu tiên trong 20 chunk đầu, bằng 0 khi không tìm thấy. Mọi truy vấn truyền `target_bai` cho cả BM25 và Dense, và kết quả được hậu kiểm `bai_so <= target_bai`.

Ngày 2026-12-05, cấu hình kết hợp đạt cả hai ngưỡng trên tập 42 câu dùng để so sánh và chọn cấu hình. Mức tăng MRR@20 so với cấu hình ưu tiên bài là 0,0232. Số câu tìm được trang nhãn trong top 5 giảm từ 41 xuống 40. Cần một tập độc lập để ước lượng hiệu quả trên truy vấn mới.


Truy vấn được tạo từ tên bài, mô tả YCCĐ và loại nội dung (lý thuyết, ví dụ, bài tập). Trang đúng là trang của một chunk SGK cùng loại nội dung, được chọn và xác nhận tự động từ corpus. Đây là tập nhãn nguồn kiểm chứng được. Các câu hỏi và độ liên quan sư phạm của từng trang chưa được giáo viên đánh giá thủ công. Có nhiều trang của một bài có thể cùng phù hợp với câu hỏi khái quát, nên phép đo hiện tại cần được đọc cùng giới hạn này.

Model embedding là `bkai-foundation-models/vietnamese-bi-encoder`. Model xếp hạng lại là `cross-encoder/ms-marco-MiniLM-L-6-v2`. Bộ chạy dựng lại vector index từ cùng corpus trước khi đo. SHA-256 của `chunks.jsonl` là `07f5e690c426d6cdcfa0514d029c10f7dd49ff3a50d9fd79398885facee9032e`. Các tham số và số chưa làm tròn nằm trong `eval/retrieval_report.json`.

Chạy lại bằng PowerShell trong thư mục dự án sau khi cài nhóm phụ thuộc `rag-full`.

```powershell
$env:HF_HUB_OFFLINE='1'
py -3.13 -X utf8 -m eval.retrieval_eval
```
