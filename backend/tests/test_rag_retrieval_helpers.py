from types import SimpleNamespace

from app.rag.retrieval import _Candidate, _score_vector_candidates
from app.rag.text import coverage, extract_terms


def _candidate(content: str, title: str = "部署手册", section: str = "测试环境") -> _Candidate:
    document = SimpleNamespace(
        id=1,
        title=title,
        version="v1.0",
        status="success",
        updated_at=None,
    )
    return _Candidate(
        document=document,
        knowledge_base=SimpleNamespace(id=1, name="运维库"),
        section=SimpleNamespace(id=1, title=section, page_from=2),
        chunk=SimpleNamespace(content=content, qdrant_point_id="p1"),
    )


def test_extract_terms_and_coverage() -> None:
    terms = extract_terms("测试环境部署失败怎么办？")
    assert "部署" in terms
    assert "测试" in terms
    assert "怎么" not in terms
    assert coverage("测试环境部署失败的排查步骤", terms) > 0.5
    assert coverage("完全无关的工单回复规范", terms) == 0.0


def test_score_vector_candidates_combines_dense_sparse_and_lexical() -> None:
    terms = extract_terms("测试环境部署失败")
    candidate = _candidate("测试环境部署失败时先检查依赖服务")
    scored = _score_vector_candidates(
        {"p1": candidate},
        dense_ranking=["p1"],
        sparse_ranking=["p1"],
        dense_scores={"p1": 0.7},
        sparse_scores={"p1": 1.2},
        terms=terms,
        rrf_k=60,
        dense_min_score=0.25,
    )
    assert "p1" in scored
    hit = scored["p1"]
    assert hit.sources == {"dense", "sparse"}
    assert hit.confidence > 0.5
    assert hit.score > 0


def test_score_vector_candidates_filters_unrelated_hash_hits() -> None:
    terms = extract_terms("VPN 无法连接")
    candidate = _candidate("工单提交后多久会有人回复")
    scored = _score_vector_candidates(
        {"p1": candidate},
        dense_ranking=["p1"],
        sparse_ranking=[],
        dense_scores={"p1": 0.05},
        sparse_scores={},
        terms=terms,
        rrf_k=60,
        dense_min_score=0.25,
    )
    assert scored == {}
