import asyncio
import json
from types import SimpleNamespace

import httpx

from app.core.config import Settings
from app.rag.llm import LLMClient, parse_sse_lines
from app.rag.prompts import build_messages


def _evidence() -> list[SimpleNamespace]:
    return [
        SimpleNamespace(
            document=SimpleNamespace(title="运维手册"),
            section=SimpleNamespace(title="服务重启排查", page_from=3),
            text="先检查依赖服务状态，再查看应用日志。",
        )
    ]


def test_build_messages_contains_evidence_and_weak_hint() -> None:
    messages = build_messages(
        question="服务反复重启怎么办？",
        evidence=_evidence(),
        weak=True,
        context_question="测试环境部署失败",
    )
    assert messages[0]["role"] == "system"
    assert "证据强度偏弱" in messages[0]["content"]
    assert "[1] 《运维手册》 / 服务重启排查，第 3 页" in messages[1]["content"]
    assert "上一轮问题" in messages[1]["content"]
    assert "用户问题：服务反复重启怎么办？" in messages[1]["content"]


def test_parse_sse_lines_extracts_delta_content() -> None:
    lines = [
        'data: {"choices":[{"delta":{"content":"先检查"}}]}',
        "",
        "data: not-json",
        'data: {"choices":[{"delta":{"content":"依赖服务"}}]}',
        "data: [DONE]",
        'data: {"choices":[{"delta":{"content":"不应出现"}}]}',
    ]
    assert parse_sse_lines(lines) == ["先检查", "依赖服务"]


def test_llm_client_streams_openai_compatible_chunks() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content)
        body = (
            'data: {"choices":[{"delta":{"content":"结论"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"如下"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=body.encode("utf-8"),
        )

    settings = Settings(
        llm_base_url="http://llm.internal/v1",
        llm_model="internal-chat",
        llm_api_key="sk-test",
    )
    client = LLMClient(settings, transport=httpx.MockTransport(handler))

    async def collect() -> list[str]:
        return [
            chunk
            async for chunk in client.stream(
                question="服务反复重启怎么办？",
                evidence=_evidence(),
            )
        ]

    chunks = asyncio.run(collect())
    assert chunks == ["结论", "如下"]
    assert captured["url"] == "http://llm.internal/v1/chat/completions"
    assert captured["auth"] == "Bearer sk-test"
    assert captured["body"]["stream"] is True
    assert captured["body"]["model"] == "internal-chat"


def test_llm_client_not_configured() -> None:
    client = LLMClient(Settings(llm_base_url="", llm_model=""))
    assert client.is_configured is False
