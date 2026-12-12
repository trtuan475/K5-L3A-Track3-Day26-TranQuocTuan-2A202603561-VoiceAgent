"""Tool (function calling) mà LLM được phép gọi.

Logic tool viết thuần Python (``search_knowledge``) để test offline; phần adapter
cho Pipecat (``knowledge_tool_schema`` + ``make_knowledge_handler``) chỉ là lớp mỏng.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from .config import AgentConfig
from .knowledge import KnowledgeBase

SEARCH_KNOWLEDGE = "search_knowledge"


def search_knowledge(
    kb: KnowledgeBase, cfg: AgentConfig, query: str, user_text: str | None = None
) -> dict[str, Any]:
    """Kết quả trả cho LLM. Luôn có ``found``; khi found=false không có dữ liệu để bịa.

    LLM hay viết lại câu hỏi và thêm từ ("sơ cứu", "cách sử dụng"…) làm lệch tìm kiếm từ khoá.
    Nếu có ``user_text`` (câu người dùng vừa nói), tìm bằng cả hai và giữ kết quả có điểm cao hơn.
    """
    candidates = [q.strip() for q in (query or "", user_text or "") if q and q.strip()]
    if not candidates:
        return {"found": False, "reason": "empty_query", "results": []}
    best_query, best_hits = candidates[0], []
    for candidate in dict.fromkeys(candidates):  # bỏ trùng, giữ thứ tự (query của LLM trước)
        hits = kb.search(candidate, top_k=cfg.kb_top_k, min_score=cfg.kb_min_score)
        if hits and (not best_hits or hits[0].score > best_hits[0].score):
            best_query, best_hits = candidate, hits
    return {
        "found": bool(best_hits),
        "query": best_query,
        "results": [h.as_dict() for h in best_hits],
    }


def last_user_text(messages: list[Any]) -> str:
    """Nội dung tin nhắn ``user`` gần nhất trong context (chuỗi hoặc danh sách phần text)."""
    for message in reversed(messages):
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return " ".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            ).strip()
    return ""


def knowledge_tool_schema():
    from pipecat.adapters.llm.schemas.function_schema import FunctionSchema

    return FunctionSchema(
        name=SEARCH_KNOWLEDGE,
        description=(
            "Tìm câu trả lời trong tài liệu nội bộ. Gọi tool này cho mọi câu hỏi kiến thức "
            "trước khi trả lời."
        ),
        properties={
            "query": {
                "type": "string",
                "description": (
                    "Câu hỏi của người dùng, giữ gần nguyên văn các từ người dùng đã nói; "
                    "chỉ bỏ từ đệm, không diễn giải hay thêm từ mới."
                ),
            }
        },
        required=["query"],
    )


def make_knowledge_handler(kb: KnowledgeBase, cfg: AgentConfig):
    async def handler(params) -> None:
        query = str(params.arguments.get("query", ""))
        messages = getattr(getattr(params, "context", None), "messages", None) or []
        result = search_knowledge(kb, cfg, query, user_text=last_user_text(messages))
        logger.info(
            "tool={} query={!r} used={!r} found={} top_score={}",
            SEARCH_KNOWLEDGE,
            query,
            result.get("query"),
            result["found"],
            result["results"][0]["score"] if result["results"] else None,
        )
        await params.result_callback(result)

    return handler
