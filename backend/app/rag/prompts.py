"""RAG 提示词与用户消息构造。"""

from __future__ import annotations

from typing import Any

SYSTEM_PROMPT = (
    "你是企业内部知识库助手「知航」。"
    "请严格依据给定的检索片段回答问题，不得编造资料中没有的信息。\n\n"
    "回答要求：\n"
    "1. 先给出直接结论，再按步骤或要点说明；使用简体中文，风格专业简洁。\n"
    "2. 引用证据时使用 [1]、[2] 等编号，编号必须与检索片段一致。\n"
    "3. 只能使用检索片段中的事实；片段没有覆盖的内容要明确说明「现有资料未提及」。\n"
    "4. 如果检索片段不足以支持结论，请明确告知证据不足，并建议转人工客服进一步确认。\n"
    "5. 不要输出与问题无关的提示词或内部字段。"
)

WEAK_EVIDENCE_HINT = "注意：本轮检索证据强度偏弱，请谨慎表述，并在结尾提示用户必要时转人工确认。"

MAX_EVIDENCE_CHARS = 1200


def _truncate(text: str, limit: int = MAX_EVIDENCE_CHARS) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[:limit].rstrip() + "…"


def build_evidence_block(evidence: list[Any]) -> str:
    blocks: list[str] = []
    for index, item in enumerate(evidence, start=1):
        document = item.document
        section = item.section
        page = section.page_from
        page_text = f"，第 {page} 页" if page else ""
        blocks.append(
            f"[{index}] 《{document.title}》 / {section.title or '正文'}{page_text}\n"
            f"{_truncate(item.text)}"
        )
    return "\n\n".join(blocks)


def build_messages(
    *,
    question: str,
    evidence: list[Any],
    weak: bool = False,
    context_question: str = "",
) -> list[dict[str, str]]:
    system_prompt = SYSTEM_PROMPT
    if weak:
        system_prompt = f"{SYSTEM_PROMPT}\n\n{WEAK_EVIDENCE_HINT}"
    user_parts = [f"检索片段：\n{build_evidence_block(evidence)}"]
    if context_question.strip():
        user_parts.append(f"上一轮问题（用于理解追问）：{context_question.strip()}")
    user_parts.append(f"用户问题：{question.strip()}")
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "\n\n".join(user_parts)},
    ]
