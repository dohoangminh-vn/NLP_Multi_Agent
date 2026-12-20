# Đánh giá tầng truy hồi tuần 2

Chạy lại ngày 2026-12-05 trên 860 chunk từ CT GDPT 2018, SGK và SBT Tin học 10 KNTT. Bộ đánh giá gồm 42 truy vấn, ba truy vấn cho mỗi Bài 16–29. Nhãn SGK dùng **số trang in** (86–144), đã đối chiếu với chân trang PDF và `source_chunk_id` trong corpus. Trang vật lý PDF lớn hơn trang in một đơn vị; manifest vẫn dùng trang vật lý để đọc PDF.

| Cấu hình | Recall@5 | MRR@20 |
| --- | ---: | ---: |
| BM25 với tách từ tiếng Việt | 0,7619 | 0,6276 |
| Dense | 0,8571 | 0,5908 |
| Hybrid + Cross-Encoder, kết hợp hạng từ vựng | 0,9524 | 0,8520 |
| Hybrid với metadata bài, mục và loại nội dung trong reranker | 0,9762 | 0,7411 |

Cấu hình Hybrid mặc định đạt hai ngưỡng `Recall@5 >= 0,90` và `MRR@20 >= 0,85` trên tập 42 câu này. Recall@5 là tỷ lệ trang nhãn xuất hiện trong năm chunk đầu; MRR@20 là trung bình nghịch đảo thứ hạng của trang đúng đầu tiên trong 20 chunk đầu. Mọi truy vấn truyền `target_bai` cho BM25 và Dense; kết quả được hậu kiểm `bai_so <= target_bai`.

Truy vấn được tạo từ tên bài, mô tả YCCĐ và loại nội dung. Nhãn được chọn từ chunk SGK có cùng loại nội dung và kiểm chứng với corpus. Chưa có đánh giá thủ công của giáo viên về mức phù hợp sư phạm, và một truy vấn khái quát có thể có nhiều trang phù hợp. Vì bộ câu này cũng được dùng khi chọn cấu hình, cần đánh giá thêm trên tập truy vấn độc lập.

Embedding: `bkai-foundation-models/vietnamese-bi-encoder`. Reranker: `cross-encoder/ms-marco-MiniLM-L-6-v2`. Bộ chạy dựng lại vector index đánh giá từ cùng corpus. SHA-256 của `data/processed/chunks.jsonl`: `099a15aecd39fe1596d7ae47ef0c5d8f495ca6eb409fefcba82c42037244f684`. Số chưa làm tròn nằm trong `eval/retrieval_report.json`.

Chạy lại bằng PowerShell trong thư mục dự án sau khi cài nhóm phụ thuộc `rag-full`:

```powershell
$env:HF_HUB_OFFLINE='1'
py -3.13 -X utf8 -m eval.retrieval_eval
```