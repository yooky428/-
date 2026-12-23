import pytest

from app.core.exceptions import AppError
from app.modules.search.service import make_snippet, parse_knowledge_base_ids


def test_parse_knowledge_base_ids_deduplicates() -> None:
    assert parse_knowledge_base_ids(" 1, 2,2,3 ") == [1, 2, 3]
    assert parse_knowledge_base_ids(None) == []
    assert parse_knowledge_base_ids("") == []


@pytest.mark.parametrize("raw", ["abc", "1,,x", "0", "-1"])
def test_parse_knowledge_base_ids_rejects_invalid(raw: str) -> None:
    with pytest.raises(AppError):
        parse_knowledge_base_ids(raw)


def test_make_snippet_centers_keyword() -> None:
    text = "前缀" * 80 + "关键步骤" + "后缀" * 80
    snippet = make_snippet(text, "关键步骤")
    assert "关键步骤" in snippet
    assert snippet.startswith("…") and snippet.endswith("…")


def test_make_snippet_handles_short_or_missing_text() -> None:
    assert make_snippet(None, "x") == ""
    assert make_snippet("短文本", "不存在") == "短文本"
