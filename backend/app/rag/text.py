"""检索文本工具：中英文词项切分、覆盖率计算与 LIKE 转义。"""

from __future__ import annotations

import re

STOP_WORDS = {
    "如何",
    "怎么",
    "怎样",
    "什么",
    "为何",
    "哪些",
    "哪个",
    "可以",
    "能否",
    "是否",
    "需要",
    "应该",
    "请问",
    "一下",
    "我们",
    "你们",
    "这个",
    "那个",
    "以及",
    "还有",
    "的话",
    "时候",
}

_TOKEN_RUN = re.compile(r"[一-鿿]+|[a-z0-9][a-z0-9_.-]*")
_LATIN_TOKEN = re.compile(r"[a-z0-9][a-z0-9_.-]*")


def extract_terms(text: str) -> set[str]:
    """提取中文二元组/短词与英文数字词项，过滤常见停用词。"""
    lowered = text.lower()
    terms: set[str] = set()
    for chunk in _TOKEN_RUN.findall(lowered):
        if _LATIN_TOKEN.fullmatch(chunk):
            if len(chunk) >= 2 and chunk not in STOP_WORDS:
                terms.add(chunk)
            continue
        if len(chunk) == 1:
            terms.add(chunk)
            continue
        for index in range(len(chunk) - 1):
            bigram = chunk[index : index + 2]
            if bigram not in STOP_WORDS:
                terms.add(bigram)
        if 2 < len(chunk) <= 6 and chunk not in STOP_WORDS:
            terms.add(chunk)
    return terms


def coverage(text: str, terms: set[str]) -> float:
    """计算文本命中的查询词项覆盖率，范围 0~1。"""
    if not terms:
        return 0.0
    lowered = text.lower()
    matched = sum(1 for term in terms if term in lowered)
    return matched / len(terms)


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
