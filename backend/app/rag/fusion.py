"""多路召回融合。"""

from __future__ import annotations

from collections.abc import Iterable, Sequence


def reciprocal_rank_fusion(rankings: Iterable[Sequence[str]], *, k: int = 60) -> dict[str, float]:
    """Reciprocal Rank Fusion：对多路有序召回结果按名次累加融合分。"""
    scores: dict[str, float] = {}
    safe_k = max(1, k)
    for ranking in rankings:
        seen: set[str] = set()
        for rank, item in enumerate(ranking, start=1):
            if item in seen:
                continue
            seen.add(item)
            scores[item] = scores.get(item, 0.0) + 1.0 / (safe_k + rank)
    return scores
