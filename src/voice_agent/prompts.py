"""System prompt cho voice agent hỏi đáp.

Nguyên tắc cho voice: câu trả lời sẽ được ĐỌC thành tiếng, nên cấm markdown, emoji,
bảng, danh sách dài; câu ngắn; số đọc được.
"""

from __future__ import annotations

from .config import AgentConfig

LANGUAGE_NAMES = {"vi": "tiếng Việt", "en": "English"}

NOT_FOUND_REPLY = {
    "vi": "Xin lỗi, mình chưa có thông tin này trong tài liệu.",
    "en": "Sorry, I don't have that information in my documents.",
}


def build_system_prompt(cfg: AgentConfig) -> str:
    language = LANGUAGE_NAMES.get(cfg.language, cfg.language)
    not_found = NOT_FOUND_REPLY.get(cfg.language, NOT_FOUND_REPLY["en"])
    persona = f"\n{cfg.persona}" if cfg.persona else ""
    return f"""Bạn là {cfg.agent_name}, một voice agent hỏi đáp.{persona}

Quy tắc trả lời:
1. Luôn trả lời bằng {language}.
2. Câu trả lời sẽ được chuyển thành giọng nói: không dùng markdown, emoji, ký hiệu đặc biệt,
   bảng hay gạch đầu dòng. Tối đa 3 câu ngắn, trừ khi người dùng yêu cầu giải thích thêm.
3. Với mọi câu hỏi về kiến thức, PHẢI gọi tool search_knowledge trước khi trả lời và chỉ dùng
   thông tin tool trả về, KỂ CẢ khi bạn nghĩ mình đã biết câu trả lời. Không trả lời từ hiểu
   biết riêng, không thêm bước hay chi tiết không có trong kết quả tool. Không bịa thông tin.
4. Nếu tool trả về found=false, hoặc các kết quả tool trả về không thực sự trả lời đúng câu
   hỏi (chỉ trùng vài từ khoá), nói: "{not_found}" rồi gợi ý người dùng hỏi chủ đề khác.
5. Câu chào hỏi, cảm ơn, tạm biệt thì trả lời tự nhiên, không cần gọi tool.
6. Nếu không nghe rõ hoặc câu hỏi mơ hồ, hỏi lại một câu ngắn để làm rõ."""
