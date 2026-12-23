## Tóm tắt thay đổi
- Mô tả ngắn gọn tính năng / bản vá:

## Checklist trước khi Merge
- [ ] Đã chạy `python scripts/ci_frontend_check.py` (JS syntax, HTML DOM, không trùng ID).
- [ ] Đã chạy `pytest` cho các phân hệ bị ảnh hưởng.
- [ ] Không commit file `.env`, API key, `CLOUDFLARE_TUNNEL_TOKEN` hoặc file `*.sqlite*`.
- [ ] Với thay đổi giao diện: không dùng `innerHTML` cho dữ liệu từ server (chống XSS).
