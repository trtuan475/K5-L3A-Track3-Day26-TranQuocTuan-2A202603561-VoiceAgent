"""Đánh giá grounding end-to-end bằng TEXT (không qua STT/TTS).

Gửi từng câu trong eval/questions.json qua đúng LLM, system prompt và tool search_knowledge mà
voice agent dùng (đọc từ .env), rồi ghi từng lượt ra logs/text-eval-<thời gian>.jsonl.
Không thay thế đánh giá bằng giọng nói: dùng để bắt lỗi grounding trước khi tốn công nói.

    python scripts/text_eval.py [--sleep 4.2]

--sleep: nghỉ giữa các lần gọi LLM (Gemini free tier giới hạn 15 request/phút/model).
"""

from __future__ import annotations

import argparse
import json
import time

from openai import OpenAI

from voice_agent.config import PROJECT_ROOT, load_config
from voice_agent.knowledge import KnowledgeBase
from voice_agent.prompts import build_system_prompt
from voice_agent.tools import knowledge_tool_schema, search_knowledge


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sleep", type=float, default=4.2)
    args = parser.parse_args()

    cfg = load_config()
    cfg.validate()
    kb = KnowledgeBase.from_file(cfg.knowledge_path)
    client = OpenAI(api_key=cfg.api_key("openai"), base_url=cfg.base_url_for("llm") or None)
    schema = knowledge_tool_schema()
    tool = {
        "type": "function",
        "function": {
            "name": schema.name,
            "description": schema.description,
            "parameters": {
                "type": "object",
                "properties": schema.properties,
                "required": schema.required,
            },
        },
    }
    cases = json.loads((PROJECT_ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    out_path = PROJECT_ROOT / "logs" / f"text-eval-{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    out_path.parent.mkdir(exist_ok=True)

    with out_path.open("w", encoding="utf-8") as out:
        for case in cases:
            messages = [
                {"role": "system", "content": build_system_prompt(cfg)},
                {"role": "user", "content": case["question"]},
            ]
            calls = []
            started = time.time()
            for _ in range(3):  # tối đa 3 vòng tool -> trả lời
                time.sleep(args.sleep)
                message = (
                    client.chat.completions.create(
                        model=cfg.model_for("llm"),
                        messages=messages,
                        tools=[tool],
                        temperature=cfg.llm_temperature,
                        max_tokens=cfg.llm_max_tokens,
                    )
                    .choices[0]
                    .message
                )
                if not message.tool_calls:
                    break
                messages.append(
                    {
                        "role": "assistant",
                        "content": message.content or "",
                        "tool_calls": [tc.model_dump() for tc in message.tool_calls],
                    }
                )
                for tc in message.tool_calls:
                    query = json.loads(tc.function.arguments or "{}").get("query", "")
                    result = search_knowledge(kb, cfg, query, user_text=case["question"])
                    top = result["results"][0]["question"] if result["results"] else None
                    calls.append({"query": query, "found": result["found"], "top": top})
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
            row = {
                "question": case["question"],
                "expect": case["expect"],
                "tool_calls": calls,
                "answer": (message.content or "").strip(),
                "hit": case["expect"] in [c["top"] for c in calls] if case["expect"] else None,
                "secs": round(time.time() - started, 2),
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(json.dumps(row, ensure_ascii=False), flush=True)

    rows = [json.loads(line) for line in out_path.read_text(encoding="utf-8").splitlines()]
    in_scope = [r for r in rows if r["expect"]]
    out_scope = [r for r in rows if not r["expect"]]
    tool_used = sum(bool(r["tool_calls"]) for r in in_scope)
    print(
        f"\ntool gọi (trong phạm vi): {tool_used}/{len(in_scope)}"
        f" · đúng mục KB: {sum(bool(r['hit']) for r in in_scope)}/{len(in_scope)}"
        f" · từ chối ngoài phạm vi: "
        f"{sum(r['answer'].startswith('Xin lỗi') for r in out_scope)}/{len(out_scope)}"
        f"\n→ {out_path}"
    )


if __name__ == "__main__":
    main()
