from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import CurrentUserDep, DbSession
from app.core.exceptions import AppError, ErrorCode
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.db.base import utcnow
from app.models.ticket import Notification
from app.modules.tickets import service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", summary="当前用户通知列表")
def list_notifications(
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    unread_only: Annotated[bool, Query()] = False,
) -> dict:
    base = service.notification_query(current_user, unread_only)
    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
    rows = db.execute(base.offset(params.offset).limit(params.limit)).scalars().all()
    return success(
        build_page(
            [service.serialize_notification(db, row) for row in rows],
            total,
            params,
        )
    )


@router.get("/unread-count", summary="未读通知数")
def unread_count(current_user: CurrentUserDep, db: DbSession) -> dict:
    return success({"count": service.unread_notification_count(db, current_user.user.id)})


@router.post("/{notification_id}/read", summary="标记单条通知已读")
def mark_read(notification_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != current_user.user.id:
        raise AppError(ErrorCode.NOT_FOUND, "通知不存在")
    if notification.read_at is None:
        notification.read_at = utcnow()
        db.commit()
    return success(service.serialize_notification(db, notification), message="已标记为已读")


@router.post("/read-all", summary="全部标记已读")
def read_all(current_user: CurrentUserDep, db: DbSession) -> dict:
    updated = service.mark_notifications_read(db, current_user)
    db.commit()
    return success({"updated_count": updated}, message="通知已全部标记为已读")
