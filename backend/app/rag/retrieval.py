"""混合检索：Qdrant dense + sparse 双路召回，RRF 融合与词项重排。

所有候选结果均会回查 MySQL 做二次权限校验：仅保留 active 知识库、success 文档、
active 切片；当 Qdrant 不可用或未命中时降级为 MySQL 关键词检索。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.document import Document, DocumentChunk, DocumentSection
from app.models.knowledge import KnowledgeBase
from app.rag.embeddings import get_embedding_provider
from app.rag.fusion import reciprocal_rank_fusion
from app.rag.rerank import cross_encoder_scores
from app.rag.text import coverage as term_coverage
from app.rag.text import escape_like, extract_terms
from app.rag.vector_store import get_vector_store

logger = get_logger(__name__)

FALLBACK_SCAN_LIMIT = 300
FALLBACK_LIKE_TERMS = 8


@dataclass
class RetrievalHit:
    document: Document
    knowledge_base: KnowledgeBase
    section: DocumentSection
    chunk: DocumentChunk | None
    score: float
    confidence: float
    dense_score: float = 0.0
    sparse_score: float = 0.0
    lexical_score: float = 0.0
    sources: tuple[str, ...] = ()

    @property
    def text(self) -> str:
        return self.chunk.content if self.chunk is not None else self.section.content


@dataclass
class _Candidate:
    document: Document
    knowledge_base: KnowledgeBase
    section: DocumentSection
    chunk: DocumentChunk | None
    score: float = 0.0
    confidence: float = 0.0
    dense_score: float = 0.0
    sparse_score: float = 0.0
    lexical_score: float = 0.0
    sources: set[str] = field(default_factory=set)

    @property
    def text(self) -> str:
        return self.chunk.content if self.chunk is not None else self.section.content

    @property
    def title_text(self) -> str:
        return f"{self.document.title}\n{self.section.title}".lower()


def _lexical_metrics(candidate: _Candidate, terms: set[str]) -> tuple[float, bool]:
    body = f"{candidate.title_text}\n{candidate.text}".lower()
    matched = term_coverage(body, terms)
    title_matched = any(term in candidate.title_text for term in terms)
    return matched, title_matched


def _load_candidates(
    db: Session,
    kb_ids: list[int],
    point_ids: set[str],
) -> dict[str, _Candidate]:
    if not point_ids:
        return {}
    rows = db.execute(
        select(DocumentChunk, DocumentSection, Document, KnowledgeBase)
        .join(DocumentSection, DocumentSection.id == DocumentChunk.section_id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(KnowledgeBase, KnowledgeBase.id == Document.knowledge_base_id)
        .where(
            DocumentChunk.qdrant_point_id.in_(point_ids),
            DocumentChunk.active.is_(True),
            Document.knowledge_base_id.in_(kb_ids),
            Document.status == "success",
            KnowledgeBase.status == "active",
        )
    ).all()
    candidates: dict[str, _Candidate] = {}
    for chunk, section, document, knowledge_base in rows:
        candidates[chunk.qdrant_point_id] = _Candidate(
            document=document,
            knowledge_base=knowledge_base,
            section=section,
            chunk=chunk,
        )
    return candidates


def _score_vector_candidates(
    candidates: dict[str, _Candidate],
    *,
    dense_ranking: list[str],
    sparse_ranking: list[str],
    dense_scores: dict[str, float],
    sparse_scores: dict[str, float],
    terms: set[str],
    rrf_k: int,
    dense_min_score: float,
) -> dict[str, _Candidate]:
    fused = reciprocal_rank_fusion([dense_ranking, sparse_ranking], k=rrf_k)
    dense_ids = set(dense_ranking)
    sparse_ids = set(sparse_ranking)
    scored: dict[str, _Candidate] = {}
    for point_id, candidate in candidates.items():
        candidate.dense_score = dense_scores.get(point_id, 0.0)
        candidate.sparse_score = sparse_scores.get(point_id, 0.0)
        coverage, title_hit = _lexical_metrics(candidate, terms)
        dense_similarity = max(0.0, candidate.dense_score)
        if coverage <= 0 and dense_similarity < dense_min_score:
            continue
        candidate.lexical_score = coverage
        candidate.score = (
            fused.get(point_id, 0.0) + coverage * 0.025 + (0.005 if title_hit else 0.0)
        )
        semantic_confidence = 0.6 * min(1.0, dense_similarity) + 0.4 * coverage
        candidate.confidence = min(1.0, max(coverage, semantic_confidence))
        if point_id in dense_ids:
            candidate.sources.add("dense")
        if point_id in sparse_ids:
            candidate.sources.add("sparse")
        scored[point_id] = candidate
    return scored


def _fallback_like_terms(terms: set[str]) -> list[str]:
    ordered = sorted(terms, key=lambda term: (-len(term), term))
    return ordered[:FALLBACK_LIKE_TERMS]


def _fallback_chunks(
    db: Session,
    kb_ids: list[int],
    terms: set[str],
) -> dict[str, _Candidate]:
    like_terms = _fallback_like_terms(terms)
    if not like_terms:
        return {}
    conditions = []
    for term in like_terms:
        pattern = f"%{escape_like(term)}%"
        conditions.extend(
            [
                DocumentChunk.content.like(pattern, escape="\\"),
                DocumentSection.title.like(pattern, escape="\\"),
                Document.title.like(pattern, escape="\\"),
            ]
        )
    rows = db.execute(
        select(DocumentChunk, DocumentSection, Document, KnowledgeBase)
        .join(DocumentSection, DocumentSection.id == DocumentChunk.section_id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(KnowledgeBase, KnowledgeBase.id == Document.knowledge_base_id)
        .where(
            Document.knowledge_base_id.in_(kb_ids),
            Document.status == "success",
            KnowledgeBase.status == "active",
            DocumentChunk.active.is_(True),
            or_(*conditions),
        )
        .limit(FALLBACK_SCAN_LIMIT)
    ).all()
    candidates: dict[str, _Candidate] = {}
    for chunk, section, document, knowledge_base in rows:
        candidate = _Candidate(
            document=document,
            knowledge_base=knowledge_base,
            section=section,
            chunk=chunk,
            sources={"keyword"},
        )
        coverage, title_hit = _lexical_metrics(candidate, terms)
        if coverage <= 0:
            continue
        candidate.lexical_score = coverage
        candidate.confidence = coverage
        candidate.score = coverage * 0.03 + (0.005 if title_hit else 0.0)
        candidates[chunk.qdrant_point_id] = candidate
    return candidates


def _fallback_sections(
    db: Session,
    kb_ids: list[int],
    terms: set[str],
) -> dict[str, _Candidate]:
    like_terms = _fallback_like_terms(terms)
    if not like_terms:
        return {}
    conditions = []
    for term in like_terms:
        pattern = f"%{escape_like(term)}%"
        conditions.extend(
            [
                DocumentSection.content.like(pattern, escape="\\"),
                DocumentSection.title.like(pattern, escape="\\"),
                Document.title.like(pattern, escape="\\"),
            ]
        )
    rows = db.execute(
        select(DocumentSection, Document, KnowledgeBase)
        .join(Document, Document.id == DocumentSection.document_id)
        .join(KnowledgeBase, KnowledgeBase.id == Document.knowledge_base_id)
        .where(
            Document.knowledge_base_id.in_(kb_ids),
            Document.status == "success",
            KnowledgeBase.status == "active",
            or_(*conditions),
        )
        .limit(FALLBACK_SCAN_LIMIT)
    ).all()
    candidates: dict[str, _Candidate] = {}
    for section, document, knowledge_base in rows:
        candidate = _Candidate(
            document=document,
            knowledge_base=knowledge_base,
            section=section,
            chunk=None,
            sources={"keyword"},
        )
        coverage, title_hit = _lexical_metrics(candidate, terms)
        if coverage <= 0:
            continue
        candidate.lexical_score = coverage
        candidate.confidence = coverage
        candidate.score = coverage * 0.03 + (0.005 if title_hit else 0.0)
        candidates[f"section:{section.id}"] = candidate
    return candidates


def _to_hit(candidate: _Candidate) -> RetrievalHit:
    return RetrievalHit(
        document=candidate.document,
        knowledge_base=candidate.knowledge_base,
        section=candidate.section,
        chunk=candidate.chunk,
        score=candidate.score,
        confidence=candidate.confidence,
        dense_score=candidate.dense_score,
        sparse_score=candidate.sparse_score,
        lexical_score=candidate.lexical_score,
        sources=tuple(sorted(candidate.sources)),
    )


def retrieve_hybrid(
    db: Session,
    knowledge_bases: list[KnowledgeBase],
    question: str,
    *,
    context_question: str = "",
    limit: int | None = None,
) -> list[RetrievalHit]:
    settings = get_settings()
    if not knowledge_bases or not question.strip():
        return []
    kb_ids = [kb.id for kb in knowledge_bases]
    kb_ids = [kb_id for kb_id in kb_ids if kb_id is not None]
    if not kb_ids:
        return []
    query_text = question.strip()
    if context_question.strip():
        query_text = f"{context_question.strip()}\n{query_text}"
    terms = extract_terms(query_text)
    final_limit = limit or settings.retrieval_final_top_k

    candidates: dict[str, _Candidate] = {}
    try:
        provider = get_embedding_provider()
        query_vector = provider.embed_query(query_text)
        store = get_vector_store()
        dense_hits, sparse_hits = store.search(
            kb_ids=kb_ids,
            query=query_vector,
            provider_name=provider.name,
            dense_limit=settings.retrieval_dense_top_k,
            sparse_limit=settings.retrieval_sparse_top_k,
        )
        dense_ranking = [hit.point_id for hit in dense_hits]
        sparse_ranking = [hit.point_id for hit in sparse_hits]
        dense_scores = {hit.point_id: hit.score for hit in dense_hits}
        sparse_scores = {hit.point_id: hit.score for hit in sparse_hits}
        point_ids = set(dense_ranking) | set(sparse_ranking)
        loaded = _load_candidates(db, kb_ids, point_ids)
        candidates = _score_vector_candidates(
            loaded,
            dense_ranking=dense_ranking,
            sparse_ranking=sparse_ranking,
            dense_scores=dense_scores,
            sparse_scores=sparse_scores,
            terms=terms,
            rrf_k=settings.retrieval_rrf_k,
            dense_min_score=settings.retrieval_dense_min_score,
        )
    except Exception as exc:
        logger.warning("rag_vector_retrieval_failed", error=str(exc))

    min_confidence = settings.retrieval_min_confidence
    candidates = {
        point_id: candidate
        for point_id, candidate in candidates.items()
        if candidate.confidence >= min_confidence
    }

    if not candidates and terms:
        fallback = _fallback_chunks(db, kb_ids, terms)
        if not fallback:
            fallback = _fallback_sections(db, kb_ids, terms)
        candidates = {
            point_id: candidate
            for point_id, candidate in fallback.items()
            if candidate.confidence >= min_confidence
        }
        if candidates:
            logger.info("rag_keyword_fallback_used", candidates=len(candidates))

    if not candidates:
        return []

    ordered = sorted(candidates.values(), key=lambda item: item.score, reverse=True)
    top = ordered[:final_limit]
    rerank_scores = cross_encoder_scores(query_text, [item.text for item in top])
    if rerank_scores is not None and len(rerank_scores) == len(top):
        for candidate, rerank_score in zip(top, rerank_scores, strict=True):
            candidate.score += rerank_score * 0.06
            candidate.sources.add("rerank")
        top.sort(key=lambda item: item.score, reverse=True)
    return [_to_hit(candidate) for candidate in top]
