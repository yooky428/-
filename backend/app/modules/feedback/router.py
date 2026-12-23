from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import CurrentUserDep, DbSession
from app.core.exceptions import ForbiddenError
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.models.feedback import Feedback
from app.modules.feedback import service

router = APIRouter(prefix="/feedback", tags=["feedback"])


def _check_user_filter(current_user: CurrentUserDep, user_id: int | None) -> None:
    if user_id is not None and not service.can_read_all(current_user):
        raise ForbiddenError("仅客服或全局管理员可按用户筛选反馈")


@router.get("", summary="反馈明细列表")
def list_feedback(
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    rating: Annotated[str | None, Query(pattern="^(up|down)$")] = None,
    reason: Annotated[str | None, Query(max_length=120)] = None,
    outcome: Annotated[str | None, Query(max_length=32)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    created_from: Annotated[str | None, Query(max_length=40)] = None,
    created_to: Annotated[str | None, Query(max_length=40)] = None,
    user_id: Annotated[int | None, Query(ge=1)] = None,
) -> dict:
    _check_user_filter(current_user, user_id)
    query = service.feedback_query(
        db=db,
        current_user=current_user,
        rating=rating,
        reason=reason,
        outcome=outcome,
        q=q,
        created_from=created_from,
        created_to=created_to,
        user_id=user_id,
    )
    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    rows = list(
        db.execute(
            query.order_by(Feedback.created_at.desc(), Feedback.id.desc())
            .offset(params.offset)
            .limit(params.limit)
        ).all()
    )
    return success(build_page(service.serialize_feedbacks(db, rows), total, params))


@router.get("/stats", summary="反馈统计与主要原因")
def feedback_stats(
    current_user: CurrentUserDep,
    db: DbSession,
    rating: Annotated[str | None, Query(pattern="^(up|down)$")] = None,
    reason: Annotated[str | None, Query(max_length=120)] = None,
    outcome: Annotated[str | None, Query(max_length=32)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    created_from: Annotated[str | None, Query(max_length=40)] = None,
    created_to: Annotated[str | None, Query(max_length=40)] = None,
    user_id: Annotated[int | None, Query(ge=1)] = None,
) -> dict:
    _check_user_filter(current_user, user_id)
    return success(
        service.stats(
            db,
            current_user,
            rating=rating,
            reason=reason,
            outcome=outcome,
            q=q,
            created_from=created_from,
            created_to=created_to,
            user_id=user_id,
        )
    )


@router.get("/{feedback_id}", summary="反馈详情")
def get_feedback(feedback_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    feedback, run = service.get_feedback(db, current_user, feedback_id)
    return success(service.serialize_feedback_detail(db, feedback, run))
