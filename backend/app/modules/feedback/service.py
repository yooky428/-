"""反馈洞察：按角色范围查询反馈明细、详情与统计。"""

from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import Select, false, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.exceptions import AppError, ErrorCode, ForbiddenError
from app.models.feedback import Feedback
from app.models.knowledge import KBMember, KnowledgeBase
from app.models.qa import CitationSnapshot, QARun
from app.models.ticket import Ticket
from app.models.user import User
from app.modules.tickets import service as ticket_service

OUTCOMES = ("answer", "weak", "refusal", "escalated")
RATING_LABELS = {"up": "有帮助", "down": "没帮助"}


def can_read_feedback(current_user: CurrentUser) -> bool:
    return any(role in current_user.roles for role in ("agent", "kb_admin", "global_admin"))


def can_read_all(current_user: CurrentUser) -> bool:
    """客服与全局管理员可查看全部反馈；kb_admin 仅限管理的知识库。"""
    return any(role in current_user.roles for role in ("agent", "global_admin"))


def ensure_feedback_reader(current_user: CurrentUser) -> None:
    if not can_read_feedback(current_user):
        raise ForbiddenError("没有查看反馈的权限")


def managed_knowledge_base_ids(db: Session, user_id: int) -> list[int]:
    return list(
        db.execute(
            select(KBMember.knowledge_base_id)
            .join(KnowledgeBase, KnowledgeBase.id == KBMember.knowledge_base_id)
            .where(
                KBMember.user_id == user_id,
                KBMember.is_admin.is_(True),
                KnowledgeBase.status == "active",
            )
        ).scalars()
    )


def _scope_conditions(db: Session, current_user: CurrentUser) -> list[Any]:
    ensure_feedback_reader(current_user)
    if can_read_all(current_user):
        return []

    managed_ids = managed_knowledge_base_ids(db, current_user.user.id)
    if not managed_ids:
        return [false()]

    citation_run_ids = select(CitationSnapshot.qa_run_id).where(
        CitationSnapshot.knowledge_base_id.in_(managed_ids),
        CitationSnapshot.qa_run_id.is_not(None),
    )
    ticket_run_ids = select(Ticket.qa_run_id).where(
        Ticket.knowledge_base_id.in_(managed_ids),
        Ticket.qa_run_id.is_not(None),
    )
    return [or_(Feedback.qa_run_id.in_(citation_run_ids), Feedback.qa_run_id.in_(ticket_run_ids))]


def parse_boundary(value: str, *, end: bool) -> datetime:
    try:
        if len(value) == 10:
            parsed_date = date.fromisoformat(value)
            parsed = datetime.combine(parsed_date, time.max if end else time.min, tzinfo=UTC)
        else:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC).replace(tzinfo=None)
    except ValueError as exc:
        raise AppError(ErrorCode.INVALID_REQUEST, "时间范围格式不正确") from exc


def _filter_conditions(
    *,
    rating: str | None,
    reason: str | None,
    outcome: str | None,
    q: str | None,
    created_from: str | None,
    created_to: str | None,
    user_id: int | None,
) -> list[Any]:
    conditions: list[Any] = []
    if rating:
        if rating not in RATING_LABELS:
            raise AppError(ErrorCode.INVALID_REQUEST, "评价类型不合法")
        conditions.append(Feedback.rating == rating)
    if reason:
        conditions.append(Feedback.reason == reason)
    if outcome:
        if outcome not in OUTCOMES:
            raise AppError(ErrorCode.INVALID_REQUEST, "回答类型不合法")
        conditions.append(QARun.outcome == outcome)
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                QARun.question.like(pattern),
                QARun.answer_text.like(pattern),
                QARun.clarification.like(pattern),
            )
        )
    from_dt = parse_boundary(created_from, end=False) if created_from else None
    to_dt = parse_boundary(created_to, end=True) if created_to else None
    if from_dt and to_dt and to_dt < from_dt:
        raise AppError(ErrorCode.INVALID_REQUEST, "结束时间不能早于开始时间")
    if from_dt:
        conditions.append(Feedback.created_at >= from_dt)
    if to_dt:
        conditions.append(Feedback.created_at <= to_dt)
    if user_id is not None:
        conditions.append(Feedback.user_id == user_id)
    return conditions


def feedback_query(
    *,
    db: Session,
    current_user: CurrentUser,
    rating: str | None = None,
    reason: str | None = None,
    outcome: str | None = None,
    q: str | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    user_id: int | None = None,
) -> Select[Any]:
    conditions = _scope_conditions(db, current_user) + _filter_conditions(
        rating=rating,
        reason=reason,
        outcome=outcome,
        q=q,
        created_from=created_from,
        created_to=created_to,
        user_id=user_id,
    )
    return select(Feedback, QARun).join(QARun, QARun.id == Feedback.qa_run_id).where(*conditions)


def _names(db: Session, user_ids: set[int]) -> dict[int, User]:
    if not user_ids:
        return {}
    return {
        user.id: user for user in db.execute(select(User).where(User.id.in_(user_ids))).scalars()
    }


def _citation_map(db: Session, run_ids: list[int]) -> dict[int, list[CitationSnapshot]]:
    if not run_ids:
        return {}
    mapping: dict[int, list[CitationSnapshot]] = {}
    rows = db.execute(
        select(CitationSnapshot)
        .where(CitationSnapshot.qa_run_id.in_(run_ids))
        .order_by(CitationSnapshot.id)
    ).scalars()
    for row in rows:
        if row.qa_run_id is not None:
            mapping.setdefault(row.qa_run_id, []).append(row)
    return mapping


def _ticket_map(db: Session, run_ids: list[int]) -> dict[int, Ticket]:
    if not run_ids:
        return {}
    mapping: dict[int, Ticket] = {}
    rows = db.execute(
        select(Ticket).where(Ticket.qa_run_id.in_(run_ids)).order_by(Ticket.id.desc())
    ).scalars()
    for ticket in rows:
        if ticket.qa_run_id is not None:
            mapping.setdefault(ticket.qa_run_id, ticket)
    return mapping


def _knowledge_bases(
    citations: list[CitationSnapshot], ticket: Ticket | None
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[int] = set()
    for citation in citations:
        if citation.knowledge_base_id is None or citation.knowledge_base_id in seen:
            continue
        seen.add(citation.knowledge_base_id)
        result.append(
            {
                "id": citation.knowledge_base_id,
                "name": citation.knowledge_base_name or "已删除知识库",
            }
        )
    if ticket and ticket.knowledge_base_id is not None and ticket.knowledge_base_id not in seen:
        result.append(
            {
                "id": ticket.knowledge_base_id,
                "name": ticket.knowledge_base_name or "已删除知识库",
            }
        )
    return result


def serialize_feedbacks(db: Session, rows: list[tuple[Feedback, QARun]]) -> list[dict[str, Any]]:
    if not rows:
        return []
    run_ids = [run.id for _, run in rows]
    users = _names(db, {feedback.user_id for feedback, _ in rows})
    citations = _citation_map(db, run_ids)
    tickets = _ticket_map(db, run_ids)

    items: list[dict[str, Any]] = []
    for feedback, run in rows:
        run_citations = citations.get(run.id, [])
        ticket = tickets.get(run.id)
        author = users.get(feedback.user_id)
        items.append(
            {
                "id": feedback.id,
                "user_id": feedback.user_id,
                "user_name": author.name if author else "已注销用户",
                "user_avatar_key": author.avatar_key if author else None,
                "qa_run_id": feedback.qa_run_id,
                "rating": feedback.rating,
                "rating_label": RATING_LABELS.get(feedback.rating, feedback.rating),
                "reason": feedback.reason,
                "question": run.question,
                "outcome": run.outcome,
                "answer_preview": run.answer_text[:160],
                "knowledge_bases": _knowledge_bases(run_citations, ticket),
                "citation_count": len(run_citations),
                "ticket_id": ticket.id if ticket else None,
                "created_at": feedback.created_at,
                "updated_at": feedback.updated_at,
            }
        )
    return items


def get_feedback(
    db: Session, current_user: CurrentUser, feedback_id: int
) -> tuple[Feedback, QARun]:
    row = db.execute(
        feedback_query(db=db, current_user=current_user).where(Feedback.id == feedback_id)
    ).first()
    if row is None:
        raise AppError(ErrorCode.NOT_FOUND, "反馈不存在")
    return row[0], row[1]


def serialize_feedback_detail(db: Session, feedback: Feedback, run: QARun) -> dict[str, Any]:
    item = serialize_feedbacks(db, [(feedback, run)])[0]
    user = db.get(User, feedback.user_id)
    citations = _citation_map(db, [run.id]).get(run.id, [])
    ticket = _ticket_map(db, [run.id]).get(run.id)
    item["user"] = {
        "id": feedback.user_id,
        "name": user.name if user else "已注销用户",
        "avatar_key": user.avatar_key if user else None,
    }
    item["answer_text"] = run.answer_text
    item["clarification"] = run.clarification
    item["citations"] = ticket_service.serialize_citations(db, citations)
    item["ticket"] = (
        {
            "id": ticket.id,
            "subject": ticket.subject,
            "status": ticket.status,
            "status_label": ticket_service.STATUS_LABELS.get(ticket.status, ticket.status),
            "knowledge_base_id": ticket.knowledge_base_id,
            "knowledge_base_name": ticket.knowledge_base_name,
        }
        if ticket
        else None
    )
    return item


def stats(
    db: Session,
    current_user: CurrentUser,
    *,
    rating: str | None = None,
    reason: str | None = None,
    outcome: str | None = None,
    q: str | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    user_id: int | None = None,
) -> dict[str, Any]:
    conditions = _scope_conditions(db, current_user) + _filter_conditions(
        rating=rating,
        reason=reason,
        outcome=outcome,
        q=q,
        created_from=created_from,
        created_to=created_to,
        user_id=user_id,
    )
    subquery = (
        select(Feedback).join(QARun, QARun.id == Feedback.qa_run_id).where(*conditions).subquery()
    )

    counts = {
        rating_value: int(count)
        for rating_value, count in db.execute(
            select(subquery.c.rating, func.count()).group_by(subquery.c.rating)
        ).all()
    }
    total = sum(counts.values())
    up = counts.get("up", 0)
    down = counts.get("down", 0)

    reason_rows = db.execute(
        select(subquery.c.reason, func.count())
        .where(subquery.c.reason != "")
        .group_by(subquery.c.reason)
        .order_by(func.count().desc(), subquery.c.reason.asc())
        .limit(5)
    ).all()
    return {
        "total": total,
        "up": up,
        "down": down,
        "up_rate": round(up / total, 4) if total else 0.0,
        "top_reasons": [
            {"reason": reason_value, "count": int(count)} for reason_value, count in reason_rows
        ],
    }
