import math

from app.rag.embeddings import EmbeddingVector, HashEmbeddingProvider


def _cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def test_hash_embedding_is_deterministic_and_normalized() -> None:
    provider = HashEmbeddingProvider(dimension=128)
    first = provider.embed_query("测试环境部署失败怎么排查")
    second = provider.embed_query("测试环境部署失败怎么排查")
    assert isinstance(first, EmbeddingVector)
    assert first == second
    assert len(first.dense) == 128
    norm = math.sqrt(sum(value * value for value in first.dense))
    assert math.isclose(norm, 1.0, rel_tol=1e-6)
    assert first.sparse_indices == sorted(set(first.sparse_indices))
    assert len(first.sparse_indices) == len(first.sparse_values)
    assert all(value > 0 for value in first.sparse_values)


def test_hash_embedding_prefers_related_text() -> None:
    provider = HashEmbeddingProvider(dimension=512)
    query = provider.embed_query("测试环境部署失败服务反复重启")
    related = provider.embed_query("测试环境部署失败时先检查服务日志与依赖")
    unrelated = provider.embed_query("工单提交后客服多久回复")
    assert _cosine(query.dense, related.dense) > _cosine(query.dense, unrelated.dense)
    related_terms = set(related.sparse_indices)
    unrelated_terms = set(unrelated.sparse_indices)
    assert len(set(query.sparse_indices) & related_terms) > len(
        set(query.sparse_indices) & unrelated_terms
    )


def test_hash_embedding_handles_empty_text() -> None:
    provider = HashEmbeddingProvider(dimension=64)
    vector = provider.embed_query("")
    assert vector.dense == [0.0] * 64
    assert vector.sparse_indices == []
    assert vector.sparse_values == []
