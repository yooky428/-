"""Embedding 适配层：BGE-M3（dense + sparse）与离线确定性特征哈希实现。"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_FEATURE_RUN = re.compile(r"[一-鿿]+|[a-z0-9][a-z0-9_.-]*")
_LATIN_TOKEN = re.compile(r"[a-z0-9][a-z0-9_.-]*")
_SPARSE_MODULUS = 2**31 - 1


@dataclass(frozen=True)
class EmbeddingVector:
    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]


class EmbeddingProvider(Protocol):
    name: str
    dimension: int

    def embed_documents(self, texts: list[str]) -> list[EmbeddingVector]: ...

    def embed_query(self, text: str) -> EmbeddingVector: ...


def _features(text: str) -> list[str]:
    features: list[str] = []
    for chunk in _FEATURE_RUN.findall(text.lower()):
        if _LATIN_TOKEN.fullmatch(chunk):
            if len(chunk) >= 2:
                features.append(chunk)
            continue
        features.extend(chunk)
        features.extend(chunk[index : index + 2] for index in range(len(chunk) - 1))
        if 2 < len(chunk) <= 6:
            features.append(chunk)
    return features


def _digest(feature: str) -> int:
    return int.from_bytes(
        hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest(),
        "big",
    )


def _normalize_dense(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in values))
    if norm <= 0:
        return values
    return [value / norm for value in values]


class HashEmbeddingProvider:
    """无权重依赖的确定性嵌入：dense 特征哈希 + sparse 词项权重。

    用于本地开发、测试与未配置 BGE-M3 权重时的可运行降级方案；
    与 BGE-M3 保持 1024 维，Qdrant 中通过 embedding_provider payload 隔离向量空间。
    """

    name = "hash"

    def __init__(self, dimension: int = 1024) -> None:
        self.dimension = dimension

    def _embed(self, text: str) -> EmbeddingVector:
        counts = Counter(_features(text))
        dense = [0.0] * self.dimension
        sparse: dict[int, float] = {}
        for feature, count in counts.items():
            weight = 1.0 + math.log(count)
            digest = _digest(f"dense:{feature}")
            index = digest % self.dimension
            sign = 1.0 if (digest >> 63) & 1 else -1.0
            dense[index] += sign * weight
            sparse_index = _digest(f"sparse:{feature}") % _SPARSE_MODULUS
            sparse[sparse_index] = sparse.get(sparse_index, 0.0) + weight
        dense = _normalize_dense(dense)
        indices = sorted(sparse)
        values = [sparse[index] for index in indices]
        return EmbeddingVector(dense=dense, sparse_indices=indices, sparse_values=values)

    def embed_documents(self, texts: list[str]) -> list[EmbeddingVector]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> EmbeddingVector:
        return self._embed(text)


class BGEM3EmbeddingProvider:
    """BGE-M3 本地推理适配器，首次调用时延迟加载模型。"""

    name = "bge_m3"

    def __init__(
        self,
        model_name_or_path: str,
        *,
        dimension: int = 1024,
        batch_size: int = 16,
    ) -> None:
        self.model_name_or_path = model_name_or_path
        self.dimension = dimension
        self.batch_size = batch_size
        self._model = None

    def _load(self):
        if self._model is None:
            from FlagEmbedding import BGEM3FlagModel

            self._model = BGEM3FlagModel(self.model_name_or_path, use_fp16=False)
        return self._model

    def _encode(self, texts: list[str]) -> list[EmbeddingVector]:
        output = self._load().encode(
            texts,
            batch_size=self.batch_size,
            max_length=1024,
            return_dense=True,
            return_sparse=True,
            return_colbert_vecs=False,
        )
        dense_vectors = output["dense_vecs"]
        lexical_weights = output["lexical_weights"]
        results: list[EmbeddingVector] = []
        for dense_vector, weights in zip(dense_vectors, lexical_weights, strict=True):
            dense = _normalize_dense([float(value) for value in dense_vector])
            sparse: dict[int, float] = {}
            items = weights.items() if isinstance(weights, dict) else enumerate(weights)
            for token, weight in items:
                numeric = float(weight)
                if numeric <= 0:
                    continue
                try:
                    index = int(token) % _SPARSE_MODULUS
                except (TypeError, ValueError):
                    index = _digest(f"sparse:{token}") % _SPARSE_MODULUS
                sparse[index] = sparse.get(index, 0.0) + numeric
            indices = sorted(sparse)
            results.append(
                EmbeddingVector(
                    dense=dense,
                    sparse_indices=indices,
                    sparse_values=[sparse[index] for index in indices],
                )
            )
        return results

    def embed_documents(self, texts: list[str]) -> list[EmbeddingVector]:
        if not texts:
            return []
        return self._encode(texts)

    def embed_query(self, text: str) -> EmbeddingVector:
        return self._encode([text])[0]


def _local_path_exists(model_path: str) -> bool:
    if not model_path:
        return False
    try:
        return Path(model_path).expanduser().exists()
    except OSError:
        return False


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    choice = settings.embedding_provider.strip().lower()
    if choice == "hash":
        return HashEmbeddingProvider(settings.embedding_dimension)
    if choice in {"bge_m3", "bge-m3", "bge"}:
        model_path = settings.embedding_model_path or settings.embedding_model
        return BGEM3EmbeddingProvider(
            model_path,
            dimension=settings.embedding_dimension,
            batch_size=settings.embedding_batch_size,
        )
    # auto：配置了本地权重才加载 BGE-M3，否则使用确定性哈希向量，保证离线可运行。
    model_path = settings.embedding_model_path or settings.embedding_model
    if _local_path_exists(settings.embedding_model_path) or _local_path_exists(
        settings.embedding_model
    ):
        return BGEM3EmbeddingProvider(
            model_path,
            dimension=settings.embedding_dimension,
            batch_size=settings.embedding_batch_size,
        )
    logger.info(
        "embedding_provider_fallback",
        provider="hash",
        reason="bge_m3_weights_not_configured",
    )
    return HashEmbeddingProvider(settings.embedding_dimension)


def reset_embedding_provider_cache() -> None:
    get_embedding_provider.cache_clear()
