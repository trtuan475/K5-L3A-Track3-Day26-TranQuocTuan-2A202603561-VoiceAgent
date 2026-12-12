from __future__ import annotations

from voice_agent.config import load_config
from voice_agent.knowledge import KnowledgeBase, parse_markdown
from voice_agent.tools import last_user_text, search_knowledge

KB_TEXT = """## Hộp sơ cứu cần có những gì?
Gạc, băng cuộn, kéo.

## Bị bong gân trẹo cổ chân thì xử lý thế nào?
Nghỉ ngơi, chườm lạnh, băng ép, kê cao.
"""


def _kb():
    return KnowledgeBase(parse_markdown(KB_TEXT))


def test_user_text_rescues_llm_query_with_extra_words(base_env):
    cfg = load_config(base_env)
    # LLM thêm "sơ cứu" -> khớp nhầm "Hộp sơ cứu"; câu gốc của người dùng khớp đúng.
    result = search_knowledge(
        _kb(), cfg, "sơ cứu trẹo chân sưng", user_text="trẹo chân sưng cổ chân"
    )
    assert result["found"] is True
    assert result["results"][0]["question"].startswith("Bị bong gân")
    assert result["query"] == "trẹo chân sưng cổ chân"


def test_llm_query_kept_when_better(base_env):
    cfg = load_config(base_env)
    result = search_knowledge(_kb(), cfg, "bong gân cổ chân", user_text="ờ cho mình hỏi cái")
    assert result["query"] == "bong gân cổ chân"


def test_out_of_scope_stays_not_found(base_env):
    cfg = load_config(base_env)
    result = search_knowledge(_kb(), cfg, "giá vàng", user_text="giá vàng hôm nay bao nhiêu")
    assert result == {"found": False, "query": "giá vàng", "results": []}


def test_empty_query_and_user_text(base_env):
    assert search_knowledge(_kb(), load_config(base_env), "  ", user_text="")["found"] is False


def test_last_user_text_reads_latest_user_message():
    messages = [
        {"role": "user", "content": "câu cũ"},
        {"role": "assistant", "content": "trả lời"},
        {"role": "user", "content": [{"type": "text", "text": "câu mới"}]},
        {"role": "assistant", "content": "", "tool_calls": []},
    ]
    assert last_user_text(messages) == "câu mới"
    assert last_user_text([]) == ""
