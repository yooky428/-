"""Qdrant 向量存储适配层：dense + sparse 双向量、知识库过滤与幂等写入。"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PayloadSchemaType,
    PointIdsList,
    PointStruct,
    SparseVector,
    SparseVectorParams,
    VectorParams,
)

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.embeddings import EmbeddingVector

logger = get_logger(__name__)


class VectorStoreError(RuntimeError):
    """向量库不可用或结构不一致。"""


@dataclass(frozen=True)
class ScoredPoint:
    point_id: str
    score: float


class VectorStore:
    def __init__(
        self,
        url: str,
        collection: str,
        *,
        dimension: int = 1024,
        timeout: int = 10,
    ) -> None:
        self.url = url
        self.collection = collection
        self.dimension = dimension
        self.timeout = timeout
        self._client: QdrantClient | None = None
        self._ensured = False

    @property
    def client(self) -> QdrantClient:
        if self._client is None:
            self._client = QdrantClient(
                url=self.url,
                timeout=self.timeout,
                check_compatibility=False,
            )
        return self._client

    def _check_existing_collection(self) -> None:
        info = self.client.get_collection(self.collection)
        vectors = info.config.params.vectors
        dense_size: int | None = None
        if isinstance(vectors, dict):
            dense = vectors.get("dense")
            dense_size = getattr(dense, "size", None)
        else:
            dense_size = getattr(vectors, "size", None)
        if dense_size is not None and dense_size != self.dimension:
            raise VectorStoreError(
                f"Qdrant 集合 {self.collection} 的向量维度为 {dense_size}，"
                f"与配置的 {self.dimension} 不一致"
            )

    def ensure_collection(self) -> None:
        if self._ensured:
            return
        if self.client.collection_exists(self.collection):
            self._check_existing_collection()
        else:
            try:
                self.client.create_collection(
                    collection_name=self.collection,
                    vectors_config={
                        "dense": VectorParams(size=self.dimension, distance=Distance.COSINE)
                    },
                    sparse_vectors_config={"sparse": SparseVectorParams()},
                )
                for field_name, schema in (
                    ("kb_id", PayloadSchemaType.INTEGER),
                    ("document_id", PayloadSchemaType.INTEGER),
                    ("active", PayloadSchemaType.BOOL),
                    ("embedding_provider", PayloadSchemaType.KEYWORD),
                ):
                    try:
                        self.client.create_payload_index(
                            collection_name=self.collection,
                            field_name=field_name,
                            field_schema=schema,
                        )
                    except Exception as exc:  # pragma: no cover - 索引已存在等非致命错误
                        logger.warning(
                            "qdrant_payload_index_failed",
                            collection=self.collection,
                            field=field_name,
                            error=str(exc),
                        )
            except Exception as exc:
                if not self.client.collection_exists(self.collection):
                    raise VectorStoreError(f"创建 Qdrant 集合失败：{exc}") from exc
                self._check_existing_collection()
        self._ensured = True

    def upsert(self, points: list[PointStruct]) -> None:
        if not points:
            return
        self.ensure_collection()
        self.client.upsert(
            collection_name=self.collection,
            points=points,
            wait=True,
        )

    def delete_ids(self, point_ids: list[str]) -> None:
        if not point_ids:
            return
        self.client.delete(
            collection_name=self.collection,
            points_selector=PointIdsList(points=list(point_ids)),
            wait=True,
        )

    def delete_document(self, document_id: int) -> None:
        if not self.client.collection_exists(self.collection):
            return
        document_filter = Filter(
            must=[
                FieldCondition(key="document_id", match=MatchValue(value=document_id)),
            ]
        )
        self.client.delete(
            collection_name=self.collection,
            points_selector=document_filter,
            wait=True,
        )

    def search(
        self,
        *,
        kb_ids: list[int],
        query: EmbeddingVector,
        provider_name: str,
        dense_limit: int,
        sparse_limit: int,
    ) -> tuple[list[ScoredPoint], list[ScoredPoint]]:
        if not kb_ids:
            return [], []
        self.ensure_collection()
        must_conditions: list[Any] = [
            FieldCondition(key="active", match=MatchValue(value=True)),
            FieldCondition(
                key="kb_id",
                match=MatchAny(any=[int(kb_id) for kb_id in kb_ids]),
            ),
            FieldCondition(key="embedding_provider", match=MatchValue(value=provider_name)),
        ]
        query_filter = Filter(must=must_conditions)

        dense_response = self.client.query_points(
            collection_name=self.collection,
            query=query.dense,
            using="dense",
            query_filter=query_filter,
            limit=max(1, dense_limit),
            with_payload=False,
        )
        dense_hits = [
            ScoredPoint(point_id=str(point.id), score=float(point.score))
            for point in dense_response.points
        ]

        sparse_hits: list[ScoredPoint] = []
        if query.sparse_indices and query.sparse_values:
            sparse_response = self.client.query_points(
                collection_name=self.collection,
                query=SparseVector(
                    indices=query.sparse_indices,
                    values=query.sparse_values,
                ),
                using="sparse",
                query_filter=query_filter,
                limit=max(1, sparse_limit),
                with_payload=False,
            )
            sparse_hits = [
                ScoredPoint(point_id=str(point.id), score=float(point.score))
                for point in sparse_response.points
            ]
        return dense_hits, sparse_hits


@lru_cache
def get_vector_store() -> VectorStore:
    settings = get_settings()
    return VectorStore(
        settings.qdrant_url,
        settings.qdrant_collection,
        dimension=settings.embedding_dimension,
    )
