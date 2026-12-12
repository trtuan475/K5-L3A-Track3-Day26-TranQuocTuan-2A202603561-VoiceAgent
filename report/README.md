# Báo cáo nộp bài

## Người nộp

- Họ tên và MSSV (hoặc tên nhóm): Trần Quốc Tuấn — 2A202603561
- Lớp (L3A / L3B): L3A
- Domain đã chọn: Hướng dẫn sơ cứu ban đầu ("Trợ lý Sơ cứu"), 21 mục trong `knowledge/faq.md`

## Video demo

Dài 1–2 phút, có đủ: một câu trả lời đúng, một câu ngoài phạm vi bị từ chối, một lần ngắt lời bot.
Đặt quyền *Bất kỳ ai có đường liên kết đều xem được*.

Link video: https://drive.google.com/file/d/1TlghBU8b18XxxKZ9XjvWF0juavPux8iV/view?usp=sharing

## Khai báo sử dụng AI

| Công cụ | Dùng cho phần nào |
| --- | --- |
| Claude Code (Claude Opus) | Soạn nháp `knowledge/faq.md` và `eval/questions.json` (tổng hợp theo hướng dẫn sơ cứu của Hội Chữ thập đỏ VN / AHA / ERC); viết code + test bài nâng cao C (`latency.py`, lệnh `voice-agent latency`); hỗ trợ 9router (`OPENAI_BASE_URL`, `http_tts.py` giải mã MP3, tìm hai câu truy vấn trong `tools.py`); script `scripts/text_eval.py`; sửa prompt grounding; soạn `ARCHITECTURE.md`, `docs/EVALUATION.md`. Claude chạy thật `voice-agent eval` và `scripts/text_eval.py` (kết quả ở mục 1, 1b của EVALUATION) |
| — | Số liệu latency, transcript, kết quả hỏi bằng giọng nói và video: tự đo / tự quay, không dùng AI tạo |
