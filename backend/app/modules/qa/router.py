from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserDep, DbSession
from app.core.context import get_request_id
from app.core.exceptions import AppError, ErrorCode
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.db.base import utcnow
from app.models.feedback import Feedback
from app.models.qa import QAMessage, QARun, QAThread
from app.modules.qa import service
from app.schemas.qa import (
    AskRequest,
    FeedbackRequest,
    RegenerateRequest,
    ThreadCreate,
    ThreadUpdate,
)

router = APIRouter(prefix="/qa", tags=["qa"])


@router.get("/threads", summary="当前用户会话列表")
def list_threads(
    current_user: CurrentUserDep,
    db: DbSession,
    paging: Annotated[PageParams, Depends(page_params)],
) -> dict:
    base = select(QAThread).where(QAThread.user_id == current_user.user.id)
    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
    threads = (
        db.execute(
            base.order_by(QAThread.pinned.desc(), QAThread.updated_at.desc())
            .offset(paging.offset)
            .limit(paging.limit)
        )
        .scalars()
        .all()
    )
    counts = service.thread_message_counts(db, [thread.id for thread in threads])
    return success(
        build_page(
            [service.thread_payload(thread, counts.get(thread.id, 0)) for thread in threads],
            total,
            paging,
        )
    )


@router.post("/threads", status_code=status.HTTP_201_CREATED, summary="新建会话")
def create_thread(payload: ThreadCreate, current_user: CurrentUserDep, db: DbSession) -> dict:
    thread = service.create_thread(db, current_user, payload.title)
    db.commit()
    return success(service.thread_payload(thread), message="会话已创建")


@router.patch("/threads/{thread_id}", summary="重命名或置顶会话")
def update_thread(
    thread_id: int, payload: ThreadUpdate, current_user: CurrentUserDep, db: DbSession
) -> dict:
    thread = service.get_thread(db, current_user, thread_id)
    if payload.title is not None:
        thread.title = payload.title
    if payload.pinned is not None:
        thread.pinned = payload.pinned
    db.commit()
    return success(service.thread_payload(thread), message="会话已更新")


@router.delete("/threads/{thread_id}", summary="删除会话")
def delete_thread(thread_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    thread = service.get_thread(db, current_user, thread_id)
    generating = db.execute(
        select(QARun.id).where(QARun.thread_id == thread.id, QARun.outcome == "processing")
    ).first()
    if generating is not None:
        raise AppError(ErrorCode.CONFLICT, "会话正在生成回答，暂时不能删除")
    db.execute(QAMessage.__table__.delete().where(QAMessage.thread_id == thread.id))
    for run in db.execute(select(QARun).where(QARun.thread_id == thread.id)).scalars():
        run.thread_id = None
    db.delete(thread)
    db.commit()
    return success({"deleted": True, "thread_id": thread_id}, message="会话已删除")


@router.get("/threads/{thread_id}/messages", summary="会话消息列表")
def list_messages(
    thread_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    service.get_thread(db, current_user, thread_id)
    paging = PageParams(page=page, page_size=page_size)
    base = select(QAMessage).where(QAMessage.thread_id == thread_id)
    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
    messages = (
        db.execute(
            base.order_by(QAMessage.created_at, QAMessage.id)
            .offset(paging.offset)
            .limit(paging.limit)
        )
        .scalars()
        .all()
    )
    return success(build_page(service.enrich_messages(db, current_user, messages), total, paging))


def _unique_request_id(db: Session) -> str:
    candidate = get_request_id() or service.make_request_id()
    exists = db.execute(select(QARun.id).where(QARun.request_id == candidate)).scalar_one_or_none()
    return candidate if exists is None else service.make_request_id()


@router.post("/ask", summary="发起问答（SSE）")
def ask(payload: AskRequest, current_user: CurrentUserDep, db: DbSession) -> StreamingResponse:
    if service.user_has_active_request(current_user.user.id):
        raise AppError(ErrorCode.CONFLICT, "当前已有回答正在生成，请稍候")
    thread = service.ensure_thread_for_question(
        db, current_user, payload.thread_id, payload.question
    )
    question = service.resolve_clarification(
        db, current_user, payload.clarification, payload.question
    )
    request_id = _unique_request_id(db)
    context_question = ""
    if payload.use_context:
        previous = db.execute(
            select(QAMessage.content)
            .where(QAMessage.thread_id == thread.id, QAMessage.message_role == "user")
            .order_by(QAMessage.created_at.desc(), QAMessage.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        context_question = previous or ""
    run = QARun(
        request_id=request_id,
        user_id=current_user.user.id,
        thread_id=thread.id,
        question=question,
        clarification=payload.clarification.text if payload.clarification else "",
        context_question=context_question,
        outcome="processing",
        answer_text="",
    )
    db.add(run)
    thread.last_message_at = utcnow()
    db.commit()
    service.register_request(request_id, current_user.user.id)
    return StreamingResponse(
        service.stream_answer(
            run_id=run.id,
            request_id=request_id,
            current_user=current_user,
            question=question,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/requests/{request_id}/stop",
    status_code=status.HTTP_202_ACCEPTED,
    summary="停止正在生成的回答",
)
def stop(request_id: str, current_user: CurrentUserDep, db: DbSession) -> dict:
    if service.stop_request(request_id, current_user.user.id):
        return success({"stopping": True, "request_id": request_id}, message="正在停止生成")
    run = db.execute(
        select(QARun).where(
            QARun.request_id == request_id,
            QARun.user_id == current_user.user.id,
        )
    ).scalar_one_or_none()
    if run is None:
        raise AppError(ErrorCode.NOT_FOUND, "请求不存在")
    raise AppError(ErrorCode.CONFLICT, "回答已结束或已停止")


@router.post("/runs/{run_id}/regenerate", summary="重新生成回答（SSE）")
def regenerate(
    run_id: int,
    payload: RegenerateRequest,
    current_user: CurrentUserDep,
    db: DbSession,
) -> StreamingResponse:
    old_run = service.get_run_for_user(db, current_user, run_id)
    if old_run.outcome == "processing":
        raise AppError(ErrorCode.CONFLICT, "回答仍在生成中")
    if service.user_has_active_request(current_user.user.id):
        raise AppError(ErrorCode.CONFLICT, "当前已有回答正在生成，请稍候")

    old_run.hidden_at = utcnow()
    old_run.hidden_reason = "regenerated"
    question = old_run.question
    context_question = old_run.question if payload.use_context else ""
    request_id = _unique_request_id(db)
    run = QARun(
        request_id=request_id,
        user_id=current_user.user.id,
        thread_id=old_run.thread_id,
        question=question,
        clarification=old_run.clarification,
        context_question=context_question,
        outcome="processing",
        answer_text="",
    )
    db.add(run)
    if run.thread_id:
        thread = db.get(QAThread, run.thread_id)
        if thread and thread.user_id == current_user.user.id:
            thread.last_message_at = utcnow()
    db.commit()
    service.register_request(request_id, current_user.user.id)
    return StreamingResponse(
        service.stream_answer(
            run_id=run.id,
            request_id=request_id,
            current_user=current_user,
            question=question,
            regenerated_from_run_id=old_run.id,
            add_user_message=False,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/suggestions", summary="知识范围内的高频问题")
def suggestions(
    current_user: CurrentUserDep,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=10)] = 5,
) -> dict:
    return success(service.suggestions(db, current_user, page, page_size))


@router.put("/runs/{run_id}/feedback", summary="提交或更新回答反馈")
def upsert_feedback(
    run_id: int, payload: FeedbackRequest, current_user: CurrentUserDep, db: DbSession
) -> dict:
    run = service.get_run_for_user(db, current_user, run_id)
    if run.outcome == "processing":
        raise AppError(ErrorCode.CONFLICT, "回答仍在生成中")
    feedback = db.execute(
        select(Feedback).where(
            Feedback.user_id == current_user.user.id,
            Feedback.qa_run_id == run.id,
        )
    ).scalar_one_or_none()
    if feedback is None:
        feedback = Feedback(
            user_id=current_user.user.id,
            qa_run_id=run.id,
            rating=payload.rating,
            reason=payload.reason,
        )
        db.add(feedback)
    else:
        feedback.rating = payload.rating
        feedback.reason = payload.reason
    db.commit()
    return success(
        {
            "id": feedback.id,
            "qa_run_id": run.id,
            "rating": feedback.rating,
            "reason": feedback.reason,
            "created_at": feedback.created_at,
            "updated_at": feedback.updated_at,
        },
        message="反馈已记录",
    )


@router.delete("/runs/{run_id}/feedback", summary="撤销回答反馈")
def delete_feedback(run_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    run = service.get_run_for_user(db, current_user, run_id)
    feedback = db.execute(
        select(Feedback).where(
            Feedback.user_id == current_user.user.id,
            Feedback.qa_run_id == run.id,
        )
    ).scalar_one_or_none()
    if feedback is not None:
        db.delete(feedback)
        db.commit()
    return success({"deleted": True, "run_id": run.id}, message="反馈已撤销")
