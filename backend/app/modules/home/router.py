from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, or_, select

from app.api.deps import CurrentUserDep, DbSession
from app.core.responses import success
from app.models.document import Document
from app.models.feedback import Feedback
from app.models.knowledge import KBMember
from app.models.qa import CitationSnapshot, QARun
from app.models.ticket import Ticket
from app.models.user import User, UserRole
from app.modules.qa import service as qa_service
from app.modules.tickets import service as ticket_service

router = APIRouter(prefix="/home", tags=["home"])
ROLE_LABELS = {
    "user": "普通用户",
    "kb_admin": "知识库管理员",
    "agent": "客服人员",
    "global_admin": "全局管理员",
}


def _counts_by_status(db: DbSession, tickets_query: Any) -> dict[str, int]:
    rows = db.execute(
        select(Ticket.status, func.count(Ticket.id))
        .where(Ticket.id.in_(tickets_query.with_only_columns(Ticket.id)))
        .group_by(Ticket.status)
    ).all()
    counts = {status: int(count) for status, count in rows}
    return {
        "total": sum(counts.values()),
        "pending": counts.get("pending", 0),
        "replied": counts.get("replied", 0),
        "closed": counts.get("closed", 0),
        "cancelled": counts.get("cancelled", 0),
    }


def _managed_kb_ids(db: DbSession, user_id: int) -> list[int]:
    return list(
        db.execute(
            select(KBMember.knowledge_base_id).where(
                KBMember.user_id == user_id,
                KBMember.is_admin.is_(True),
            )
        ).scalars()
    )


def _feedback_summary(
    db: DbSession, current_user: CurrentUserDep, *, managed_kb_ids: list[int]
) -> dict[str, Any] | None:
    is_agent = current_user.has_role("agent")
    is_global = current_user.has_role("global_admin")
    is_kb_admin = current_user.has_role("kb_admin")

    query = select(Feedback.rating, func.count(Feedback.id))
    if is_global or is_agent:
        pass
    elif is_kb_admin:
        if not managed_kb_ids:
            return {"total": 0, "up": 0, "down": 0, "up_rate": 0.0}
        run_ids = select(CitationSnapshot.qa_run_id).where(
            CitationSnapshot.knowledge_base_id.in_(managed_kb_ids),
            CitationSnapshot.qa_run_id.is_not(None),
        )
        ticket_run_ids = select(Ticket.qa_run_id).where(
            Ticket.knowledge_base_id.in_(managed_kb_ids),
            Ticket.qa_run_id.is_not(None),
        )
        query = query.where(
            or_(Feedback.qa_run_id.in_(run_ids), Feedback.qa_run_id.in_(ticket_run_ids))
        )
    else:
        return None

    rows = db.execute(query.group_by(Feedback.rating)).all()
    counts = {rating: int(count) for rating, count in rows}
    total = sum(counts.values())
    up = counts.get("up", 0)
    return {
        "total": total,
        "up": up,
        "down": counts.get("down", 0),
        "up_rate": round(up / total, 4) if total else 0.0,
    }


@router.get("/summary", summary="角色化首页聚合")
def summary(current_user: CurrentUserDep, db: DbSession) -> dict:
    roles = set(current_user.roles)
    role_views: list[str] = []
    if "user" in roles or not roles:
        role_views.append("user")
    if "agent" in roles:
        role_views.append("agent")
    if "kb_admin" in roles:
        role_views.append("kb_admin")
    if "global_admin" in roles:
        role_views.append("global_admin")

    knowledge_bases = qa_service.accessible_knowledge_bases(db, current_user)
    kb_ids = [kb.id for kb in knowledge_bases]
    doc_counts = {
        kb_id: int(count)
        for kb_id, count in db.execute(
            select(Document.knowledge_base_id, func.count(Document.id))
            .where(Document.knowledge_base_id.in_(kb_ids))
            .group_by(Document.knowledge_base_id)
        ).all()
    }
    knowledge_scope = [
        {
            "id": kb.id,
            "name": kb.name,
            "description": kb.description,
            "color": kb.color,
            "document_count": doc_counts.get(kb.id, 0),
        }
        for kb in knowledge_bases
    ]

    visible_tickets = ticket_service.ticket_query(current_user)
    ticket_summary = _counts_by_status(db, visible_tickets)
    recent_tickets = list(
        db.execute(visible_tickets.order_by(Ticket.updated_at.desc()).limit(5)).scalars().all()
    )
    ticket_dynamics = ticket_service.serialize_ticket_list(db, recent_tickets, current_user)

    runs = list(
        db.execute(
            select(QARun)
            .where(
                QARun.user_id == current_user.user.id,
                QARun.hidden_at.is_(None),
                QARun.outcome != "processing",
            )
            .order_by(QARun.created_at.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )
    feedbacks, citation_counts, tickets = qa_service.fetch_history_extras(
        db, [run.id for run in runs]
    )
    recent_runs = [
        qa_service.history_item(
            run,
            user_name=current_user.user.name,
            user_avatar_key=current_user.user.avatar_key,
            feedback=feedbacks.get(run.id),
            citation_count=citation_counts.get(run.id, 0),
            ticket=tickets.get(run.id),
        )
        for run in runs
    ]

    managed_kb_ids = _managed_kb_ids(db, current_user.user.id)
    document_health: dict[str, int] | None = None
    if "global_admin" in roles:
        doc_scope = select(Document)
    elif "kb_admin" in roles:
        doc_scope = select(Document).where(Document.knowledge_base_id.in_(managed_kb_ids))
    else:
        doc_scope = None
    if doc_scope is not None:
        doc_ids = doc_scope.with_only_columns(Document.id)
        status_rows = db.execute(
            select(Document.status, func.count(Document.id))
            .where(Document.id.in_(doc_ids))
            .group_by(Document.status)
        ).all()
        status_counts = {status: int(count) for status, count in status_rows}
        parsing = sum(
            status_counts.get(status, 0)
            for status in ("pending", "queued", "processing", "parsing")
        )
        document_health = {
            "total": sum(status_counts.values()),
            "ready": status_counts.get("success", 0),
            "parsing": parsing,
            "failed": status_counts.get("failed", 0),
        }

    account_summary = None
    if "global_admin" in roles:
        status_rows = db.execute(
            select(User.status, func.count(User.id)).group_by(User.status)
        ).all()
        status_counts = {status: int(count) for status, count in status_rows}
        role_counts = {
            role: int(count)
            for role, count in db.execute(
                select(UserRole.role_code, func.count(UserRole.id)).group_by(UserRole.role_code)
            ).all()
        }
        account_summary = {
            "total": sum(status_counts.values()),
            "active": status_counts.get("active", 0),
            "disabled": status_counts.get("disabled", 0),
            "role_counts": {
                role: role_counts.get(role, 0)
                for role in ("user", "kb_admin", "agent", "global_admin")
            },
        }

    feedback_summary = _feedback_summary(db, current_user, managed_kb_ids=managed_kb_ids)
    quick_questions = [
        item["question"] for item in qa_service.suggestions(db, current_user, 1, 5)["items"]
    ]

    data: dict[str, Any] = {
        "role_views": role_views,
        "role_labels": [ROLE_LABELS.get(role, role) for role in role_views],
        "knowledge_scope": knowledge_scope,
        "ticket_summary": ticket_summary,
        "recent_runs": recent_runs,
        "quick_questions": quick_questions,
    }
    if any(role in roles for role in ("agent", "kb_admin", "global_admin")) or not roles:
        data["ticket_dynamics"] = ticket_dynamics
    if document_health is not None:
        data["document_health"] = document_health
    if feedback_summary is not None:
        data["feedback_summary"] = feedback_summary
    if account_summary is not None:
        data["account_summary"] = account_summary
    return success(data)
