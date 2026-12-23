from types import SimpleNamespace

from app.rag.chunking import ChunkDraft, chunk_sections
from app.rag.indexing import build_point_id


def test_chunk_sections_keeps_short_section_as_single_chunk() -> None:
    sections = [SimpleNamespace(content="第一段。\n第二段。")]
    drafts = chunk_sections(sections, chunk_size=600, overlap=80)
    assert len(drafts) == 1
    assert drafts[0].section_index == 0
    assert drafts[0].chunk_index == 0
    assert "第一段" in drafts[0].content
    assert len(drafts[0].content_hash) == 64


def test_chunk_sections_splits_long_content_with_overlap() -> None:
    paragraph = "测试环境部署失败时，先检查配置文件与依赖服务。" * 30
    drafts = chunk_sections(
        [SimpleNamespace(content=paragraph)],
        chunk_size=200,
        overlap=40,
    )
    assert len(drafts) > 1
    assert all(len(draft.content) <= 200 for draft in drafts)
    assert [draft.chunk_index for draft in drafts] == list(range(len(drafts)))
    assert drafts[1].content.splitlines()[0][-20:] in drafts[0].content


def test_chunk_sections_skips_empty_sections_and_tracks_indexes() -> None:
    sections = [
        SimpleNamespace(content=""),
        SimpleNamespace(content="产品使用说明"),
        SimpleNamespace(content="运维排查步骤"),
    ]
    drafts = chunk_sections(sections, chunk_size=100, overlap=10)
    assert [draft.section_index for draft in drafts] == [1, 2]
    assert [draft.chunk_index for draft in drafts] == [0, 1]
    assert drafts[0].content_hash != drafts[1].content_hash


def test_chunk_sections_is_deterministic() -> None:
    sections = [SimpleNamespace(content="同一份文档内容。")]
    first = chunk_sections(sections, chunk_size=100, overlap=10)
    second = chunk_sections(sections, chunk_size=100, overlap=10)
    assert first == second


def test_build_point_id_is_deterministic_and_content_sensitive() -> None:
    first = ChunkDraft(section_index=0, chunk_index=0, content="a", content_hash="1" * 64)
    same = ChunkDraft(section_index=0, chunk_index=0, content="a", content_hash="1" * 64)
    changed = ChunkDraft(section_index=0, chunk_index=0, content="b", content_hash="2" * 64)
    assert build_point_id(1, "v1.0", first) == build_point_id(1, "v1.0", same)
    assert build_point_id(1, "v1.0", first) != build_point_id(1, "v1.0", changed)
    assert build_point_id(1, "v1.0", first) != build_point_id(1, "v1.1", first)
