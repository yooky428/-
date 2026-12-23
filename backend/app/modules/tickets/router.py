from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUserDep, DbSession
from app.core.exceptions import AppError, ErrorCode, ForbiddenError
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.models.ticket import Ticket, TicketMessage
from app.modules.tickets import service
from app.schemas.tickets import AttachmentCreate, TicketCreate, TicketMessageCreate

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.get("", summary="工单列表")
def list_tickets(
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    source: Annotated[str | None, Query()] = None,
    creator_user_id: Annotated[int | None, Query()] = None,
    knowledge_base_id: Annotated[int | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: Annotated[str, Query(pattern="^(updated_at_desc|created_at_desc)$")] = (
        "updated_at_desc"
    ),
) -> dict:
    if status_filter and status_filter not in service.STATUS_LABELS:
        raise AppError(ErrorCode.INVALID_REQUEST, "工单状态不合法")
    if source and source not in service.SOURCE_LABELS:
        raise AppError(ErrorCode.INVALID_REQUEST, "工单来源不合法")
    if (
        creator_user_id is not None
        and not service.can_read_all(current_user)
        and creator_user_id != current_user.user.id
    ):
        raise ForbiddenError("只能查看自己的工单")

    filters = service.build_ticket_filters(
        status=status_filter,
        source=source,
        creator_user_id=creator_user_id,
        knowledge_base_id=knowledge_base_id,
        q=q,
    )
    base = service.apply_filters(service.ticket_query(current_user), filters)
    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
    order = Ticket.created_at.desc() if sort == "created_at_desc" else Ticket.updated_at.desc()
    tickets = (
        db.execute(base.order_by(order, Ticket.id.desc()).offset(params.offset).limit(params.limit))
        .scalars()
        .all()
    )
    return success(
        build_page(service.serialize_ticket_list(db, tickets, current_user), total, params)
    )


@router.post("", status_code=status.HTTP_201_CREATED, summary="手动创建工单")
def create_ticket(payload: TicketCreate, current_user: CurrentUserDep, db: DbSession) -> dict:
    ticket, _merged = service.create_ticket(
        db,
        current_user,
        subject=payload.subject,
        question=payload.question,
        knowledge_base_id=payload.knowledge_base_id,
        qa_run_id=payload.qa_run_id,
        reason=payload.reason or "manual",
        scope_text=payload.scope_text,
        source="manual",
    )
    db.commit()
    return success(
        service.ticket_detail(db, ticket, current_user),
        message="工单已创建",
    )


@router.get("/{ticket_id}", summary="工单详情")
def get_ticket(ticket_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    ticket = service.get_visible_ticket(db, current_user, ticket_id)
    return success(service.ticket_detail(db, ticket, current_user))


@router.get("/{ticket_id}/messages", summary="工单消息流")
def list_messages(
    ticket_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    ticket = service.get_visible_ticket(db, current_user, ticket_id)
    paging = PageParams(page=page, page_size=page_size)
    query = select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
    if not service.can_view_internal(current_user):
        query = query.where(TicketMessage.internal.is_(False))
    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    messages = (
        db.execute(
            query.order_by(TicketMessage.created_at, TicketMessage.id)
            .offset(paging.offset)
            .limit(paging.limit)
        )
        .scalars()
        .all()
    )
    return success(
        build_page(
            [service.serialize_message(db, message) for message in messages],
            total,
            paging,
        )
    )


@router.post(
    "/{ticket_id}/messages",
    status_code=status.HTTP_201_CREATED,
    summary="发送工单消息或内部备注",
)
def create_message(
    ticket_id: int,
    payload: TicketMessageCreate,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    ticket = service.get_visible_ticket(db, current_user, ticket_id)
    message = service.add_message(
        db,
        ticket,
        current_user,
        body=payload.body,
        internal=payload.internal,
    )
    db.commit()
    return success(
        service.serialize_message(db, message),
        message="消息已发送",
    )


@router.post(
    "/{ticket_id}/attachments",
    status_code=status.HTTP_201_CREATED,
    summary="登记工单附件元数据",
)
def add_attachment(
    ticket_id: int,
    payload: AttachmentCreate,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    ticket = service.get_visible_ticket(db, current_user, ticket_id)
    attachment = service.add_attachment(
        db,
        ticket,
        current_user,
        file_name=payload.file_name,
        file_size_bytes=payload.file_size_bytes,
        content_type=payload.content_type,
        ticket_message_id=payload.ticket_message_id,
    )
    db.commit()
    return success(
        {
            "id": attachment.id,
            "ticket_id": attachment.ticket_id,
            "ticket_message_id": attachment.ticket_message_id,
            "file_name": attachment.file_name,
            "file_size_bytes": attachment.file_size_bytes,
            "content_type": attachment.content_type,
            "has_file": False,
            "created_at": attachment.created_at,
        },
        message="附件信息已登记",
    )


@router.post("/{ticket_id}/cancel", summary="取消工单")
def cancel_ticket(ticket_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    ticket = service.get_visible_ticket(db, current_user, ticket_id)
    service.cancel_ticket(db, ticket, current_user)
    db.commit()
    return success(service.ticket_detail(db, ticket, current_user), message="工单已取消")


@router.post("/{ticket_id}/close", summary="关闭工单")
def close_ticket(ticket_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    ticket = service.get_visible_ticket(db, current_user, ticket_id)
    service.close_ticket(db, ticket, current_user)
    db.commit()
    return success(service.ticket_detail(db, ticket, current_user), message="工单已关闭")
