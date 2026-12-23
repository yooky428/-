import asyncio
import contextlib
import json
import math
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Event, Lock
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.logging import get_logger
from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.feedback import Feedback
from app.models.knowledge import KnowledgeBase
from app.models.qa import (
    CitationSnapshot,
    QAClarification,
    QAMessage,
    QARun,
    QAThread,
)
from app.models.ticket import Ticket
from app.models.user import User
from app.modules.tickets import service as ticket_service
from app.rag.embeddings import get_embedding_provider
from app.rag.llm import LLMError, get_llm_client
from app.rag.retrieval import RetrievalHit, retrieve_hybrid
from app.rag.text import extract_terms

logger = get_logger(__name__)

SUGGESTION_BANK = [
    {
        "question": "测试环境部署失败，服务反复重启应该怎么排查？",
        "keywords": ("部署", "运维"),
    },
    {
        "question": "忘记密码或验证码登录失败，应该怎么处理？",
        "keywords": ("产品", "使用"),
    },
    {
        "question": "工单提交后多久会有人回复？",
        "keywords": ("客户", "服务", "工单"),
    },
    {
        "question": "如何查看问答历史并导出记录？",
        "keywords": ("产品", "使用"),
    },
    {
        "question": "知识库成员权限和检索范围有什么关系？",
        "keywords": ("产品", "使用", "知识"),
    },
    {
        "question": "数据库迁移失败时应该先检查什么？",
        "keywords": ("部署", "运维"),
    },
    {
        "question": "客服回复工单时有哪些服务用语要求？",
        "keywords": ("客户", "服务"),
    },
]
REFUSAL_TEXT = (
    "当前可访问的知识库中没有找到足以回答这个问题的依据。为了避免编造步骤，"
    "我先不作答，并已为你转交人工客服跟进。\n\n"
    "你可以补充更具体的信息（例如产品名称、报错原文、操作步骤），我会再检索一次。"
)
REFUSAL_NO_KB_TEXT = (
    "你当前还没有被授权访问任何知识库，因此我无法检索到可靠依据。"
    "请联系知识库管理员开通权限，或先把问题转交人工客服。"
)


Evidence = RetrievalHit


@dataclass
class AnswerPlan:
    outcome: str
    evidence: list[RetrievalHit]
    citations: list[dict[str, Any]]
    answer: str
    confidence: float
    engine: str


@dataclass
class ActiveRequest:
    user_id: int
    stop_event: Event


_ACTIVE_LOCK = Lock()
_ACTIVE_REQUESTS: dict[str, ActiveRequest] = {}


def register_request(request_id: str, user_id: int) -> None:
    with _ACTIVE_LOCK:
        _ACTIVE_REQUESTS[request_id] = ActiveRequest(user_id=user_id, stop_event=Event())


def finish_request(request_id: str) -> None:
    with _ACTIVE_LOCK:
        _ACTIVE_REQUESTS.pop(request_id, None)


def user_has_active_request(user_id: int) -> bool:
    with _ACTIVE_LOCK:
        return any(item.user_id == user_id for item in _ACTIVE_REQUESTS.values())


def stop_request(request_id: str, user_id: int) -> bool:
    with _ACTIVE_LOCK:
        item = _ACTIVE_REQUESTS.get(request_id)
        if item is None or item.user_id != user_id:
            return False
        item.stop_event.set()
        return True


def make_request_id() -> str:
    return f"req_{uuid4().hex[:24]}"


def title_from_question(question: str) -> str:
    cleaned = re.sub(r"\s+", " ", question).strip()
    return (cleaned[:40] or "新会话").strip()


def thread_payload(thread: QAThread, message_count: int = 0) -> dict[str, Any]:
    return {
        "id": thread.id,
        "title": thread.title,
        "pinned": thread.pinned,
        "last_message_at": thread.last_message_at,
        "created_at": thread.created_at,
        "updated_at": thread.updated_at,
        "message_count": message_count,
    }


def get_thread(db: Session, current_user: CurrentUser, thread_id: int) -> QAThread:
    thread = db.get(QAThread, thread_id)
    if thread is None or thread.user_id != current_user.user.id:
        raise AppError(ErrorCode.NOT_FOUND, "会话不存在")
    return thread


def create_thread(db: Session, current_user: CurrentUser, title: str = "新会话") -> QAThread:
    thread = QAThread(user_id=current_user.user.id, title=title[:40] or "新会话")
    db.add(thread)
    db.flush()
    return thread


def ensure_thread_for_question(
    db: Session, current_user: CurrentUser, thread_id: int | None, question: str
) -> QAThread:
    if thread_id is None:
        return create_thread(db, current_user, title_from_question(question))
    return get_thread(db, current_user, thread_id)


def resolve_clarification(
    db: Session, current_user: CurrentUser, payload: Any, question: str
) -> str:
    if payload is None:
        return question
    clarification = db.execute(
        select(QAClarification).where(QAClarification.request_id == payload.request_id)
    ).scalar_one_or_none()
    if (
        clarification is None
        or clarification.user_id != current_user.user.id
        or clarification.status != "pending"
        or clarification.expires_at < utcnow()
    ):
        raise AppError(ErrorCode.NOT_FOUND, "澄清请求不存在或已失效")
    clarification.status = "answered" if not payload.skipped else "skipped"
    clarification.answer_text = payload.text
    clarification.answered_at = utcnow()
    if not payload.skipped and payload.text:
        return f"{question}\n补充说明：{payload.text.strip()}"
    return question


def accessible_knowledge_bases(db: Session, current_user: CurrentUser) -> list[KnowledgeBase]:
    return ticket_service.accessible_knowledge_bases(db, current_user)


def retrieve_evidence(
    db: Session,
    knowledge_bases: list[KnowledgeBase],
    question: str,
    *,
    limit: int = 3,
    context_question: str = "",
) -> list[Evidence]:
    return retrieve_hybrid(
        db,
        knowledge_bases,
        question,
        context_question=context_question,
        limit=limit,
    )


def _embedding_name() -> str:
    try:
        return get_embedding_provider().name
    except Exception:
        return "keyword"


def _model_label(engine: str) -> str:
    settings = get_settings()
    if engine == "rag-hybrid-llm":
        return settings.llm_model or "llm"
    return f"extractive:{_embedding_name()}"


def _snippet(content: str, question: str, limit: int = 420) -> str:
    compact = re.sub(r"\s+", " ", content).strip()
    if len(compact) <= limit:
        return compact
    terms = [term for term in extract_terms(question) if len(term) >= 2]
    positions = [compact.find(term) for term in terms if compact.find(term) >= 0]
    start = max(0, (min(positions) if positions else 0) - 60)
    return compact[start : start + limit].strip() + "…"


def _answer_from_evidence(question: str, evidence: list[Evidence], outcome: str) -> str:
    parts: list[str] = []
    if outcome == "weak":
        parts.append("我找到了一些可能相关的资料，但证据强度不足，以下内容仅供初步参考：\n")
    for index, item in enumerate(evidence):
        content = re.sub(r"[ \t]+", " ", item.text).strip()
        if index == 0:
            heading = f"根据《{item.document.title}》「{item.section.title}」的说明："
            parts.append(heading)
            parts.append(content[:760])
        else:
            parts.append(
                f"\n补充参考《{item.document.title}》「{item.section.title}」：\n{content[:320]}"
            )
    if outcome == "weak":
        parts.append("\n\n如果你需要确定的处理结论，建议点击「转人工」由客服进一步确认。")
    else:
        parts.append("\n\n以上结论来自当前知识库中的原文，请以引用片段为准。")
    return "\n".join(parts).strip()


def _citation_data(evidence: list[Evidence], question: str) -> list[dict[str, Any]]:
    citations = []
    for index, item in enumerate(evidence, start=1):
        citations.append(
            {
                "id": None,
                "index": index,
                "document_id": item.document.id,
                "doc_title": item.document.title,
                "knowledge_base_id": item.knowledge_base.id,
                "knowledge_base_name": item.knowledge_base.name,
                "section_title": item.section.title,
                "page": item.section.page_from,
                "snippet": _snippet(item.text, question),
                "doc_version": item.document.version,
                "owner_name": "运营团队",
                "doc_status_at_capture": item.document.status,
                "doc_updated_at": item.document.updated_at,
                "doc_status_display": "有效",
                "knowledge_base_status_display": "正常",
            }
        )
    return citations


def _plan_answer(
    db: Session,
    current_user: CurrentUser,
    question: str,
    *,
    context_question: str = "",
) -> AnswerPlan:
    knowledge_bases = accessible_knowledge_bases(db, current_user)
    evidence = retrieve_evidence(
        db,
        knowledge_bases,
        question,
        context_question=context_question,
    )
    if not evidence:
        outcome = "refusal"
        answer = REFUSAL_NO_KB_TEXT if not knowledge_bases else REFUSAL_TEXT
        return AnswerPlan(
            outcome=outcome,
            evidence=[],
            citations=[],
            answer=answer,
            confidence=0.0,
            engine="rag-hybrid-extractive",
        )
    best = evidence[0]
    settings = get_settings()
    outcome = "answer" if best.confidence >= settings.rag_weak_threshold else "weak"
    answer = _answer_from_evidence(question, evidence, outcome)
    return AnswerPlan(
        outcome=outcome,
        evidence=evidence,
        citations=_citation_data(evidence, question),
        answer=answer,
        confidence=best.confidence,
        engine="rag-hybrid-extractive",
    )


def _sse(event: str, data: dict[str, Any], event_id: int) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"id: {event_id}\nevent: {event}\ndata: {payload}\n\n"


def _chunks(text: str, size: int = 16) -> list[str]:
    return [text[index : index + size] for index in range(0, len(text), size)] or [""]


def persist_answer(
    *,
    run_id: int,
    current_user: CurrentUser,
    question: str,
    answer_text: str,
    evidence: list[Evidence],
    citations: list[dict[str, Any]],
    outcome: str,
    stopped: bool,
    latency_ms: int,
    add_user_message: bool,
    engine: str = "rag-hybrid-extractive",
    model: str | None = None,
    confidence: float = 0.0,
) -> dict[str, Any]:
    """在独立会话中落库，避免流式响应期间持有请求级 Session。"""
    with SessionLocal() as db:
        run = db.get(QARun, run_id)
        if run is None:
            raise AppError(ErrorCode.NOT_FOUND, "问答记录不存在")
        user = db.get(User, current_user.user.id)
        if user is None:
            raise AppError(ErrorCode.NOT_FOUND, "账号不存在")

        final_outcome = outcome
        if stopped:
            final_outcome = "weak" if evidence and answer_text.strip() else "refusal"

        run.outcome = final_outcome
        run.answer_text = answer_text
        run.classification = evidence[0].knowledge_base.name if evidence else "out_of_scope"
        run.answer_payload_json = {
            "engine": engine,
            "citation_count": len(evidence),
            "confidence": round(confidence, 4),
            "retrieval_sources": sorted({source for item in evidence for source in item.sources}),
        }
        run.workflow_json = {
            "stopped": stopped,
            "stages": ["classify", "rewrite", "retrieve", "rerank", "judge", "generate"],
            "retrieval_mode": "hybrid-dense-sparse-rrf",
            "embedding_provider": _embedding_name(),
            "stop_reason": "user" if stopped else None,
        }
        run.latency_ms = latency_ms
        run.model = model or _model_label(engine)
        run.token_usage_json = {
            "input_tokens": len(question),
            "output_tokens": len(answer_text),
            "llm_used": engine.startswith("rag-hybrid-llm"),
        }

        saved_citations: list[CitationSnapshot] = []
        for item, data in zip(evidence, citations, strict=False):
            snapshot = CitationSnapshot(
                qa_run_id=run.id,
                document_id=item.document.id,
                doc_title=item.document.title,
                knowledge_base_id=item.knowledge_base.id,
                knowledge_base_name=item.knowledge_base.name,
                section_title=item.section.title,
                page=item.section.page_from,
                snippet=data["snippet"],
                doc_version=item.document.version,
                owner_name="运营团队",
                doc_status_at_capture=item.document.status,
                doc_updated_at=item.document.updated_at,
            )
            db.add(snapshot)
            saved_citations.append(snapshot)
        db.flush()

        ticket: Ticket | None = None
        merged = False
        if final_outcome == "refusal" and not stopped:
            kb = evidence[0].knowledge_base if evidence else None
            ticket, merged = ticket_service.create_ticket(
                db,
                CurrentUser(user=user, roles=current_user.roles),
                subject=title_from_question(question),
                question=question,
                knowledge_base_id=kb.id if kb else None,
                qa_run_id=run.id,
                reason="no_evidence",
                source="auto",
            )

        thread = db.get(QAThread, run.thread_id) if run.thread_id else None
        if thread is not None:
            if thread.title == "新会话":
                thread.title = title_from_question(question)
            thread.last_message_at = utcnow()
            thread.updated_at = utcnow()

        if add_user_message and thread is not None:
            db.add(
                QAMessage(
                    thread_id=thread.id,
                    message_role="user",
                    message_type="text",
                    content=question,
                    request_id=run.request_id,
                )
            )

        refreshed = [
            {
                **data,
                "id": snapshot.id,
                # payload_json 是 JSON 列，所有 datetime 必须先转成 ISO 字符串。
                "doc_updated_at": (
                    data["doc_updated_at"].isoformat()
                    if isinstance(data.get("doc_updated_at"), datetime)
                    else data.get("doc_updated_at")
                ),
                "captured_at": (
                    snapshot.captured_at.isoformat() + "Z" if snapshot.captured_at else None
                ),
            }
            for data, snapshot in zip(citations, saved_citations, strict=False)
        ]
        if thread is not None:
            payload = {
                "run_id": run.id,
                "request_id": run.request_id,
                "outcome": final_outcome,
                "stopped": stopped,
                "citations": refreshed,
                "ticket_id": ticket.id if ticket else None,
                "classification": run.classification,
            }
            db.add(
                QAMessage(
                    thread_id=thread.id,
                    message_role="assistant",
                    message_type="answer",
                    content=answer_text,
                    payload_json=payload,
                    request_id=run.request_id,
                )
            )
        db.commit()
        return {
            "run_id": run.id,
            "request_id": run.request_id,
            "thread_id": run.thread_id,
            "outcome": final_outcome,
            "answer_text": answer_text,
            "stopped": stopped,
            "citations": refreshed,
            "ticket_id": ticket.id if ticket else None,
            "ticket_merged": merged,
            "history_id": run.id,
            "classification": run.classification,
        }


async def stream_answer(
    *,
    run_id: int,
    request_id: str,
    current_user: CurrentUser,
    question: str,
    regenerated_from_run_id: int | None = None,
    add_user_message: bool = True,
) -> AsyncIterator[str]:
    started = time.perf_counter()
    event_id = 0
    answer_parts: list[str] = []
    evidence: list[Evidence] = []
    citations: list[dict[str, Any]] = []
    outcome = "refusal"
    stopped = False
    persisted: dict[str, Any] | None = None
    plan: AnswerPlan | None = None
    engine = "rag-hybrid-extractive"
    model_name: str | None = None
    confidence = 0.0
    context_question = ""

    with SessionLocal() as db:
        run = db.get(QARun, run_id)
        thread_id = run.thread_id if run else None
        context_question = run.context_question if run and run.context_question else ""
    event_id += 1
    started_payload: dict[str, Any] = {
        "request_id": request_id,
        "run_id": run_id,
        "thread_id": thread_id,
    }
    if regenerated_from_run_id is not None:
        started_payload["regenerated_from_run_id"] = regenerated_from_run_id
    yield _sse("run_started", started_payload, event_id)

    try:
        event_id += 1
        yield _sse(
            "status",
            {"stage": "classify", "label": "理解问题并确认检索范围"},
            event_id,
        )
        await asyncio.sleep(0.03)

        event_id += 1
        yield _sse(
            "status",
            {"stage": "retrieve", "label": "混合检索可访问知识库"},
            event_id,
        )
        with SessionLocal() as db:
            plan = _plan_answer(
                db,
                current_user,
                question,
                context_question=context_question,
            )
        outcome = plan.outcome
        evidence = plan.evidence
        citations = plan.citations
        answer = plan.answer
        confidence = plan.confidence
        engine = plan.engine
        model_name = _model_label(engine)
        await asyncio.sleep(0.04)

        event_id += 1
        yield _sse(
            "status",
            {"stage": "rerank", "label": "融合排序并核对证据"},
            event_id,
        )
        event_id += 1
        yield _sse(
            "status",
            {"stage": "judge", "label": "核对证据并判断置信度"},
            event_id,
        )
        for citation in citations:
            event_id += 1
            yield _sse("citation", citation, event_id)
        await asyncio.sleep(0.03)

        llm_client = get_llm_client()
        use_llm = bool(evidence) and llm_client.is_configured
        event_id += 1
        yield _sse(
            "status",
            {
                "stage": "generate",
                "label": (
                    "调用模型生成有依据的回答"
                    if use_llm
                    else ("生成有依据的回答" if evidence else "未找到依据，转交人工")
                ),
            },
            event_id,
        )
        with _ACTIVE_LOCK:
            active = _ACTIVE_REQUESTS.get(request_id)
            stop_event = active.stop_event if active else None

        if use_llm:
            produced = False
            try:
                async for delta in llm_client.stream(
                    question=question,
                    evidence=evidence,
                    weak=outcome != "answer",
                    context_question=context_question,
                ):
                    if stop_event is not None and stop_event.is_set():
                        stopped = True
                        break
                    if not delta:
                        continue
                    produced = True
                    answer_parts.append(delta)
                    event_id += 1
                    yield _sse("token", {"delta": delta}, event_id)
                if not stopped and produced:
                    engine = "rag-hybrid-llm"
                    model_name = _model_label(engine)
                elif not stopped:
                    raise LLMError("LLM 返回空内容")
            except Exception as exc:
                logger.warning("llm_generation_failed_fallback", error=str(exc))
                if not stopped and not answer_parts:
                    engine = plan.engine
                    model_name = _model_label(engine)
                    for chunk in _chunks(answer):
                        if stop_event is not None and stop_event.is_set():
                            stopped = True
                            break
                        answer_parts.append(chunk)
                        event_id += 1
                        yield _sse("token", {"delta": chunk}, event_id)
                        await asyncio.sleep(0.014)
                elif not stopped and answer_parts:
                    notice = "\n\n（模型生成中断，以上为已返回内容，请稍后重试。）"
                    answer_parts.append(notice)
                    event_id += 1
                    yield _sse("token", {"delta": notice}, event_id)
                    engine = "rag-hybrid-llm-partial"
                    model_name = get_settings().llm_model or "llm-partial"
        else:
            for chunk in _chunks(answer):
                if stop_event is not None and stop_event.is_set():
                    stopped = True
                    break
                answer_parts.append(chunk)
                event_id += 1
                yield _sse("token", {"delta": chunk}, event_id)
                await asyncio.sleep(0.014)

        answer_text = "".join(answer_parts).strip()
        latency_ms = int((time.perf_counter() - started) * 1000)
        persisted = persist_answer(
            run_id=run_id,
            current_user=current_user,
            question=question,
            answer_text=answer_text,
            evidence=evidence,
            citations=citations,
            outcome=outcome,
            stopped=stopped,
            latency_ms=latency_ms,
            add_user_message=add_user_message,
            engine=engine,
            model=model_name,
            confidence=confidence,
        )
        if persisted["ticket_id"]:
            event_id += 1
            yield _sse(
                "ticket",
                {
                    "ticket_id": persisted["ticket_id"],
                    "status": "pending",
                    "source": "auto",
                    "merged": persisted["ticket_merged"],
                },
                event_id,
            )
        event_id += 1
        yield _sse(
            "final",
            {
                "run_id": persisted["run_id"],
                "request_id": persisted["request_id"],
                "thread_id": persisted["thread_id"],
                "outcome": persisted["outcome"],
                "answer_text": persisted["answer_text"],
                "stopped": persisted["stopped"],
                "citations": persisted["citations"],
                "ticket_id": persisted["ticket_id"],
                "history_id": persisted["history_id"],
                "classification": persisted["classification"],
            },
            event_id,
        )
    finally:
        # 客户端断开（GeneratorExit）或任务取消时也落库，避免问答记录永久停在 processing。
        if persisted is None:
            answer_text = "".join(answer_parts).strip()
            latency_ms = int((time.perf_counter() - started) * 1000)
            with contextlib.suppress(Exception):
                persist_answer(
                    run_id=run_id,
                    current_user=current_user,
                    question=question,
                    answer_text=answer_text,
                    evidence=evidence,
                    citations=citations,
                    outcome=outcome,
                    stopped=True,
                    latency_ms=latency_ms,
                    add_user_message=add_user_message,
                    engine=engine,
                    model=model_name,
                    confidence=confidence,
                )
        finish_request(request_id)

    event_id += 1
    yield _sse(
        "done",
        {"request_id": request_id, "finished_at": utcnow().isoformat()},
        event_id,
    )


def message_visibility_query(current_user: CurrentUser, thread_id: int) -> Any:
    return (
        select(QAMessage)
        .where(QAMessage.thread_id == thread_id)
        .order_by(QAMessage.created_at, QAMessage.id)
    )


def enrich_messages(
    db: Session, current_user: CurrentUser, messages: list[QAMessage]
) -> list[dict[str, Any]]:
    message_payloads = [message.payload_json or {} for message in messages]
    run_ids = {payload.get("run_id") for payload in message_payloads if payload.get("run_id")}
    feedbacks: dict[int, Feedback] = {}
    ticket_ids = {
        payload.get("ticket_id") for payload in message_payloads if payload.get("ticket_id")
    }
    ticket_map: dict[int, Ticket] = {}
    if run_ids:
        for feedback in (
            db.execute(
                select(Feedback).where(
                    Feedback.user_id == current_user.user.id,
                    Feedback.qa_run_id.in_(run_ids),
                )
            )
            .scalars()
            .all()
        ):
            feedbacks[feedback.qa_run_id] = feedback
    if ticket_ids:
        for ticket in db.execute(select(Ticket).where(Ticket.id.in_(ticket_ids))).scalars():
            ticket_map[ticket.id] = ticket

    items: list[dict[str, Any]] = []
    for message, payload in zip(messages, message_payloads, strict=False):
        data = {
            "id": message.id,
            "thread_id": message.thread_id,
            "message_role": message.message_role,
            "message_type": message.message_type,
            "content": message.content,
            "request_id": message.request_id,
            "created_at": message.created_at,
            "run_id": payload.get("run_id"),
            "outcome": payload.get("outcome"),
            "stopped": payload.get("stopped", False),
            "citations": payload.get("citations", []),
            "ticket_id": payload.get("ticket_id"),
            "classification": payload.get("classification"),
            "feedback": None,
        }
        run_id = payload.get("run_id")
        if run_id and run_id in feedbacks:
            feedback = feedbacks[run_id]
            data["feedback"] = {
                "id": feedback.id,
                "rating": feedback.rating,
                "reason": feedback.reason,
                "created_at": feedback.created_at,
                "updated_at": feedback.updated_at,
            }
        ticket_id = payload.get("ticket_id")
        if ticket_id and ticket_id in ticket_map:
            data["ticket_status"] = ticket_map[ticket_id].status
        if message.message_role == "user":
            data["outcome"] = None
            data["citations"] = []
        items.append(data)
    return items


def thread_message_counts(db: Session, thread_ids: list[int]) -> dict[int, int]:
    if not thread_ids:
        return {}
    rows = db.execute(
        select(QAMessage.thread_id, func.count(QAMessage.id))
        .where(QAMessage.thread_id.in_(thread_ids))
        .group_by(QAMessage.thread_id)
    ).all()
    return {thread_id: int(count) for thread_id, count in rows}


def suggestions(
    db: Session, current_user: CurrentUser, page: int, page_size: int
) -> dict[str, Any]:
    knowledge_bases = accessible_knowledge_bases(db, current_user)
    names = " ".join(kb.name for kb in knowledge_bases)
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    recent = (
        db.execute(
            select(QARun.question)
            .where(
                QARun.user_id == current_user.user.id,
                QARun.hidden_at.is_(None),
                QARun.outcome.in_(("answer", "weak")),
            )
            .order_by(QARun.created_at.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    for question in recent:
        normalized = question.strip()
        if normalized and normalized not in seen:
            items.append({"question": normalized, "knowledge_base_name": "最近提问"})
            seen.add(normalized)

    for suggestion in SUGGESTION_BANK:
        if knowledge_bases and not any(word in names for word in suggestion["keywords"]):
            continue
        if suggestion["question"] in seen:
            continue
        matched_kb = next(
            (
                kb.name
                for kb in knowledge_bases
                if any(word in kb.name for word in suggestion["keywords"])
            ),
            "",
        )
        items.append({"question": suggestion["question"], "knowledge_base_name": matched_kb})
        seen.add(suggestion["question"])

    if not knowledge_bases:
        items = []
    total = len(items)
    start = (page - 1) * page_size
    return {
        "items": items[start : start + page_size],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": math.ceil(total / page_size) if total else 0,
        "has_next": start + page_size < total,
    }


def history_item(
    run: QARun,
    *,
    user_name: str,
    user_avatar_key: str | None = None,
    feedback: Feedback | None = None,
    citation_count: int = 0,
    ticket: Ticket | None = None,
) -> dict[str, Any]:
    return {
        "run_id": run.id,
        "question": run.question,
        "clarification": run.clarification,
        "context_question": run.context_question,
        "classification": run.classification,
        "outcome": run.outcome,
        "answer_preview": run.answer_text[:160],
        "answer_text": run.answer_text,
        "latency_ms": run.latency_ms,
        "created_at": run.created_at,
        "hidden": run.hidden_at is not None,
        "hidden_reason": run.hidden_reason,
        "user": {
            "id": run.user_id,
            "name": user_name,
            "avatar_key": user_avatar_key,
        },
        "feedback": (
            {
                "id": feedback.id,
                "rating": feedback.rating,
                "reason": feedback.reason,
                "created_at": feedback.created_at,
                "updated_at": feedback.updated_at,
            }
            if feedback
            else None
        ),
        "citation_count": citation_count,
        "ticket": (
            {
                "id": ticket.id,
                "status": ticket.status,
                "subject": ticket.subject,
            }
            if ticket
            else None
        ),
    }


def fetch_history_extras(
    db: Session, run_ids: list[int]
) -> tuple[dict[int, Feedback], dict[int, int], dict[int, Ticket]]:
    if not run_ids:
        return {}, {}, {}
    feedbacks = {
        item.qa_run_id: item
        for item in db.execute(select(Feedback).where(Feedback.qa_run_id.in_(run_ids)))
        .scalars()
        .all()
    }
    citation_counts = {
        run_id: int(count)
        for run_id, count in db.execute(
            select(CitationSnapshot.qa_run_id, func.count(CitationSnapshot.id))
            .where(CitationSnapshot.qa_run_id.in_(run_ids))
            .group_by(CitationSnapshot.qa_run_id)
        ).all()
    }
    tickets = {
        item.qa_run_id: item
        for item in db.execute(select(Ticket).where(Ticket.qa_run_id.in_(run_ids))).scalars().all()
    }
    return feedbacks, citation_counts, tickets


def get_run_for_user(db: Session, current_user: CurrentUser, run_id: int) -> QARun:
    run = db.get(QARun, run_id)
    if run is None or run.user_id != current_user.user.id:
        raise AppError(ErrorCode.NOT_FOUND, "问答记录不存在")
    return run


def recent_run_limit(window_hours: int = 24) -> Any:
    return utcnow() - timedelta(hours=window_hours)
