"""文档切片向量化与 Qdrant 写入。"""

from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

from qdrant_client.models import PointStruct, SparseVector

from app.core.logging import get_logger
from app.rag.chunking import ChunkDraft
from app.rag.embeddings import EmbeddingVector, get_embedding_provider
from app.rag.vector_store import get_vector_store

logger = get_logger(__name__)


class RagIndexError(RuntimeError):
    """可展示给用户的索引失败原因。"""


def build_point_id(document_id: int, version: str, draft: ChunkDraft) -> str:
    """确定性点 ID：同一文档版本与切片内容重试时幂等覆盖，内容变化时生成新点。"""
    key = f"zhihang:{document_id}:{version}:{draft.chunk_index}:{draft.content_hash[:16]}"
    return str(uuid5(NAMESPACE_URL, key))


def embed_drafts(drafts: list[ChunkDraft]) -> tuple[list[EmbeddingVector], str]:
    if not drafts:
        return [], get_embedding_provider().name
    provider = get_embedding_provider()
    try:
        vectors = provider.embed_documents([draft.content for draft in drafts])
    except Exception as exc:
        logger.exception("rag_embedding_failed", provider=provider.name)
        raise RagIndexError("文档向量化失败，请检查 Embedding 配置后重试") from exc
    if len(vectors) != len(drafts):
        raise RagIndexError("文档向量化结果不完整，请重试")
    return vectors, provider.name


def index_chunks(
    *,
    kb_id: int,
    document_id: int,
    version: str,
    drafts: list[ChunkDraft],
    section_ids_by_index: dict[int, int],
    vectors: list[EmbeddingVector],
    provider_name: str,
) -> list[str]:
    points: list[PointStruct] = []
    point_ids: list[str] = []
    for draft, vector in zip(drafts, vectors, strict=True):
        point_id = build_point_id(document_id, version, draft)
        payload = {
            "kb_id": kb_id,
            "document_id": document_id,
            "section_id": section_ids_by_index.get(draft.section_index),
            "doc_version": version,
            "chunk_index": draft.chunk_index,
            "active": True,
            "embedding_provider": provider_name,
        }
        points.append(
            PointStruct(
                id=point_id,
                vector={
                    "dense": vector.dense,
                    "sparse": SparseVector(
                        indices=vector.sparse_indices,
                        values=vector.sparse_values,
                    ),
                },
                payload=payload,
            )
        )
        point_ids.append(point_id)
    try:
        get_vector_store().upsert(points)
    except Exception as exc:
        logger.exception("rag_vector_upsert_failed", document_id=document_id)
        raise RagIndexError("向量索引写入失败，请稍后重试") from exc
    return point_ids


def delete_points_best_effort(point_ids: list[str]) -> None:
    if not point_ids:
        return
    try:
        get_vector_store().delete_ids(point_ids)
    except Exception as exc:
        logger.warning("rag_point_cleanup_failed", error=str(exc))


def delete_document_points_best_effort(document_id: int) -> None:
    try:
        get_vector_store().delete_document(document_id)
    except Exception as exc:
        logger.warning(
            "rag_document_points_cleanup_failed",
            document_id=document_id,
            error=str(exc),
        )
