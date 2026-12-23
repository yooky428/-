from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import func, or_, select

from app.api.deps import CurrentUserDep, DbSession
from app.core.exceptions import AppError, ErrorCode, ForbiddenError
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.db.base import utcnow
from app.models.feedback import Feedback
from app.models.qa import CitationSnapshot, QARun
from app.models.ticket import Ticket
from app.models.user import User
from app.modules.qa import service as qa_service
from app.modules.tickets import service as ticket_service

router = APIRouter(prefix="/history", tags=["history"])
OUTCOMES = ("answer", "weak", "refusal", "escalated")


def _parse_boundary(value: str, *, end: bool) -> datetime:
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


def _base_query(current_user: CurrentUserDep, user_id: int | None, include_hidden: bool) -> Any:
    query = select(QARun).where(QARun.outcome != "processing")
    if current_user.capabilities.get("history_read_all", False):
        if user_id is not None:
            query = query.where(QARun.user_id == user_id)
        if not include_hidden:
            query = query.where(QARun.hidden_at.is_(None))
    else:
        query = query.where(
            QARun.user_id == current_user.user.id,
            QARun.hidden_at.is_(None),
        )
    return query


@router.get("", summary="问答历史列表")
def list_history(
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    q: Annotated[str | None, Query(max_length=200)] = None,
    created_from: Annotated[str | None, Query()] = None,
    created_to: Annotated[str | None, Query()] = None,
    outcome: Annotated[str | None, Query()] = None,
    user_id: Annotated[int | None, Query()] = None,
    include_hidden: Annotated[bool, Query()] = False,
) -> dict:
    can_read_all = bool(current_user.capabilities.get("history_read_all"))
    if user_id is not None and not can_read_all:
        raise ForbiddenError("无权查看其他用户的问答历史")
    if include_hidden and not can_read_all:
        include_hidden = False
    if outcome and outcome not in OUTCOMES:
        raise AppError(ErrorCode.INVALID_REQUEST, "回答类型不合法")

    query = _base_query(current_user, user_id, include_hidden)
    if outcome:
        query = query.where(QARun.outcome == outcome)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            or_(
                QARun.question.like(like),
                QARun.clarification.like(like),
                QARun.context_question.like(like),
            )
        )
    from_dt = _parse_boundary(created_from, end=False) if created_from else None
    to_dt = _parse_boundary(created_to, end=True) if created_to else None
    if from_dt and to_dt and to_dt < from_dt:
        raise AppError(ErrorCode.INVALID_REQUEST, "结束时间不能早于开始时间")
    if from_dt:
        query = query.where(QARun.created_at >= from_dt)
    if to_dt:
        query = query.where(QARun.created_at <= to_dt)

    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    runs = (
        db.execute(
            query.order_by(QARun.created_at.desc(), QARun.id.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        .scalars()
        .all()
    )
    users = {
        user.id: user
        for user in db.execute(
            select(User).where(User.id.in_({run.user_id for run in runs}))
        ).scalars()
    }
    feedbacks, citation_counts, tickets = qa_service.fetch_history_extras(
        db, [run.id for run in runs]
    )
    items = [
        qa_service.history_item(
            run,
            user_name=users[run.user_id].name if run.user_id in users else "未知用户",
            user_avatar_key=users[run.user_id].avatar_key if run.user_id in users else None,
            feedback=feedbacks.get(run.id),
            citation_count=citation_counts.get(run.id, 0),
            ticket=tickets.get(run.id),
        )
        for run in runs
    ]
    return success(build_page(items, total, params))


@router.get("/export", summary="导出当前用户问答历史")
def export_history(current_user: CurrentUserDep, db: DbSession) -> JSONResponse:
    runs = (
        db.execute(
            select(QARun)
            .where(
                QARun.user_id == current_user.user.id,
                QARun.hidden_at.is_(None),
                QARun.outcome != "processing",
            )
            .order_by(QARun.created_at.desc())
        )
        .scalars()
        .all()
    )
    citation_rows: dict[int, list[CitationSnapshot]] = {}
    if runs:
        for row in db.execute(
            select(CitationSnapshot)
            .where(CitationSnapshot.qa_run_id.in_([run.id for run in runs]))
            .order_by(CitationSnapshot.id)
        ).scalars():
            citation_rows.setdefault(row.qa_run_id, []).append(row)
    items = []
    for run in runs:
        items.append(
            {
                "run_id": run.id,
                "question": run.question,
                "clarification": run.clarification,
                "outcome": run.outcome,
                "answer_text": run.answer_text,
                "created_at": run.created_at.isoformat() + "Z",
                "citations": [
                    {
                        "doc_title": row.doc_title,
                        "knowledge_base_name": row.knowledge_base_name,
                        "section_title": row.section_title,
                        "page": row.page,
                        "snippet": row.snippet,
                        "doc_version": row.doc_version,
                    }
                    for row in citation_rows.get(run.id, [])
                ],
            }
        )
    payload = {
        "exported_at": utcnow().isoformat() + "Z",
        "user": {
            "id": current_user.user.id,
            "name": current_user.user.name,
            "avatar_key": current_user.user.avatar_key,
        },
        "items": items,
    }
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": (
                f'attachment; filename="zhihang-history-{current_user.user.id}.json"'
            )
        },
    )


@router.get("/{run_id}", summary="问答历史详情")
def get_history(run_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    run = db.get(QARun, run_id)
    can_read_all = bool(current_user.capabilities.get("history_read_all"))
    if run is None or run.outcome == "processing":
        raise AppError(ErrorCode.NOT_FOUND, "问答记录不存在")
    if not can_read_all and (run.user_id != current_user.user.id or run.hidden_at is not None):
        raise AppError(ErrorCode.NOT_FOUND, "问答记录不存在")

    user = db.get(User, run.user_id)
    feedback = db.execute(select(Feedback).where(Feedback.qa_run_id == run.id)).scalar_one_or_none()
    citations = (
        db.execute(
            select(CitationSnapshot)
            .where(CitationSnapshot.qa_run_id == run.id)
            .order_by(CitationSnapshot.id)
        )
        .scalars()
        .all()
    )
    ticket = db.execute(select(Ticket).where(Ticket.qa_run_id == run.id)).scalar_one_or_none()
    data = qa_service.history_item(
        run,
        user_name=user.name if user else "未知用户",
        user_avatar_key=user.avatar_key if user else None,
        feedback=feedback,
        citation_count=len(citations),
        ticket=ticket,
    )
    data.update(
        {
            "answer_payload": run.answer_payload_json,
            "workflow": {
                key: (run.workflow_json or {}).get(key)
                for key in ("stopped", "stages", "stop_reason")
            },
            "citations": ticket_service.serialize_citations(db, list(citations)),
            "ticket": (
                {
                    "id": ticket.id,
                    "status": ticket.status,
                    "subject": ticket.subject,
                    "created_at": ticket.created_at,
                }
                if ticket
                else None
            ),
            "hidden": run.hidden_at is not None,
        }
    )
    return success(data)


@router.delete("/{run_id}", summary="删除单条问答历史")
def delete_history(run_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    run = db.get(QARun, run_id)
    if run is None:
        raise AppError(ErrorCode.NOT_FOUND, "问答记录不存在")
    if run.user_id != current_user.user.id:
        raise ForbiddenError("只能删除自己的问答历史")
    if run.hidden_at is None:
        run.hidden_at = utcnow()
        run.hidden_reason = "user_delete"
        db.commit()
    return success({"deleted": True, "run_id": run.id}, message="历史记录已删除")


@router.delete("", summary="清空当前用户全部问答历史")
def clear_history(current_user: CurrentUserDep, db: DbSession) -> dict:
    runs = (
        db.execute(
            select(QARun).where(
                QARun.user_id == current_user.user.id,
                QARun.hidden_at.is_(None),
                QARun.outcome != "processing",
            )
        )
        .scalars()
        .all()
    )
    now = utcnow()
    for run in runs:
        run.hidden_at = now
        run.hidden_reason = "user_delete"
    db.commit()
    return success({"hidden_count": len(runs)}, message="问答历史已清空")


def _trend_days(days: int = 7) -> list[date]:
    today = utcnow().date()
    return [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]
