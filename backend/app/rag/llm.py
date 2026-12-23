"""OpenAI-compatible LLM 流式客户端。"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterable
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.rag.prompts import build_messages

logger = get_logger(__name__)


class LLMError(RuntimeError):
    """LLM 网关调用失败。"""


def parse_sse_lines(lines: Iterable[str]) -> list[str]:
    """从 OpenAI-compatible SSE 行中提取增量文本，便于单元测试。"""
    chunks: list[str] = []
    for line in lines:
        if line.strip() == "data: [DONE]":
            break
        content = _extract_delta(line)
        if content:
            chunks.append(content)
    return chunks


def _extract_delta(raw: str) -> str | None:
    data = raw.strip()
    if not data.startswith("data:"):
        return None
    payload = data[5:].strip()
    if not payload or payload == "[DONE]":
        return None
    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError:
        return None
    choices = parsed.get("choices") or []
    if not choices:
        return None
    delta = choices[0].get("delta") or {}
    content = delta.get("content")
    return content if isinstance(content, str) and content else None


async def _content_from_lines(lines: AsyncIterator[str]) -> AsyncIterator[str]:
    async for line in lines:
        content = _extract_delta(line)
        if content:
            yield content
        elif line.strip() == "data: [DONE]":
            break


class LLMClient:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.llm_base_url.strip() and self.settings.llm_model.strip())

    def _endpoint(self) -> str:
        base = self.settings.llm_base_url.strip().rstrip("/")
        return f"{base}/chat/completions"

    async def stream(
        self,
        *,
        question: str,
        evidence: list[Any],
        weak: bool = False,
        context_question: str = "",
    ) -> AsyncIterator[str]:
        if not self.is_configured:
            raise LLMError("LLM 网关未配置")
        payload: dict[str, Any] = {
            "model": self.settings.llm_model.strip(),
            "messages": build_messages(
                question=question,
                evidence=evidence,
                weak=weak,
                context_question=context_question,
            ),
            "stream": True,
            "temperature": self.settings.llm_temperature,
            "max_tokens": self.settings.llm_max_tokens,
        }
        headers = {"Content-Type": "application/json"}
        api_key = self.settings.llm_api_key.strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        timeout = httpx.Timeout(self.settings.llm_timeout_seconds, connect=10.0)
        try:
            async with (
                httpx.AsyncClient(timeout=timeout, transport=self.transport) as client,
                client.stream(
                    "POST",
                    self._endpoint(),
                    json=payload,
                    headers=headers,
                ) as response,
            ):
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", errors="replace")
                    raise LLMError(f"LLM 网关返回 {response.status_code}: {body[:200]}")
                async for content in _content_from_lines(response.aiter_lines()):
                    yield content
        except httpx.HTTPError as exc:
            logger.warning("llm_request_failed", error=str(exc))
            raise LLMError(f"LLM 网关请求失败：{exc}") from exc


def get_llm_client() -> LLMClient:
    return LLMClient()
