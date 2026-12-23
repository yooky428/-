"""集成冒烟测试：连接真实 MySQL/Redis/Qdrant 验证核心链路。

默认跳过；运行方式：
    RUN_INTEGRATION=1 DATABASE_URL=... REDIS_URL=... QDRANT_URL=... pytest -q -m integration
需要先执行 alembic upgrade head、python -m app.scripts.seed
与 python -m app.scripts.reindex_documents。
"""

from __future__ import annotations

import json
import os

import pytest
from sqlalchemy import select

from app.core.redis import get_redis
from app.db.session import SessionLocal
from app.models.qa import QARun

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_INTEGRATION") != "1",
        reason="需显式设置 RUN_INTEGRATION=1 并连接真实依赖",
    ),
]


def _login_admin(client) -> str:
    captcha = client.get("/api/v1/auth/captcha")
    assert captcha.status_code == 200, captcha.text
    captcha_data = captcha.json()["data"]
    code = get_redis().get(f"auth:captcha:{captcha_data['captcha_id']}")
    assert code, "验证码应写入 Redis"
    response = client.post(
        "/api/v1/auth/login",
        json={
            "account": os.getenv("SEED_ADMIN_EMAIL", "admin@zhihang.local"),
            "password": os.getenv("SEED_ADMIN_PASSWORD", "Admin@123456"),
            "captcha_id": captcha_data["captcha_id"],
            "captcha_code": code,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]["access_token"]


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.strip().split("\n\n"):
        lines = block.splitlines()
        event = next((line[7:] for line in lines if line.startswith("event: ")), None)
        payload = next((line[6:] for line in lines if line.startswith("data: ")), None)
        if event and payload:
            events.append((event, json.loads(payload)))
    return events


def test_health_reports_all_dependencies(client) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200, response.text
    checks = response.json()["data"]["checks"]
    assert checks == {"database": True, "redis": True, "qdrant": True}


def test_login_search_and_hybrid_qa_flow(client) -> None:
    anonymous = client.get("/api/v1/search/documents", params={"q": "部署"})
    assert anonymous.status_code == 401

    token = _login_admin(client)
    headers = {"Authorization": f"Bearer {token}"}

    search = client.get(
        "/api/v1/search/documents",
        params={"q": "部署", "page": 1, "page_size": 10},
        headers=headers,
    )
    assert search.status_code == 200, search.text
    search_data = search.json()["data"]
    assert search_data["total"] >= 1
    assert any("部署运维手册" in item["document_title"] for item in search_data["items"])

    question = "测试环境部署失败，服务反复重启应该怎么排查？"
    answer = client.post(
        "/api/v1/qa/ask",
        json={"question": question, "use_context": False},
        headers=headers,
    )
    assert answer.status_code == 200, answer.text
    events = _parse_sse(answer.text)
    event_names = [name for name, _ in events]
    assert "run_started" in event_names
    assert "token" in event_names
    assert event_names[-1] == "done"

    final = next(data for name, data in events if name == "final")
    assert final["outcome"] in {"answer", "weak"}
    assert final["citations"], "回答应返回引用快照"
    assert any("部署运维手册" in citation["doc_title"] for citation in final["citations"])

    citations = [data for name, data in events if name == "citation"]
    assert citations and citations[0]["snippet"]

    with SessionLocal() as db:
        run = db.execute(select(QARun).where(QARun.request_id == final["request_id"])).scalar_one()
        assert run.outcome == final["outcome"]
        payload = run.answer_payload_json or {}
        assert str(payload.get("engine", "")).startswith("rag-hybrid")
        if os.getenv("EMBEDDING_PROVIDER", "auto") != "keyword":
            assert "dense" in (payload.get("retrieval_sources") or [])
