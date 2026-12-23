"""可选重排：默认使用词项覆盖率，可切换本地 BGE reranker。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


@lru_cache
def _get_reranker(model_path: str):
    from FlagEmbedding import FlagReranker

    return FlagReranker(model_path, use_fp16=False)


def cross_encoder_scores(query: str, texts: list[str]) -> list[float] | None:
    settings = get_settings()
    if not settings.rerank_enabled or not texts:
        return None
    model_path = settings.rerank_model_path.strip()
    if not model_path or not Path(model_path).expanduser().exists():
        logger.warning("rerank_model_unavailable", model_path=model_path)
        return None
    try:
        scores = _get_reranker(model_path).compute_score(
            [[query, text] for text in texts],
            normalize=True,
        )
    except Exception as exc:
        logger.warning("rerank_failed", error=str(exc))
        return None
    if isinstance(scores, (int, float)):
        return [float(scores)]
    return [float(score) for score in scores]
