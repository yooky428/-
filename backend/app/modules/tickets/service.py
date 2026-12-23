import re
from datetime import timedelta
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.exceptions import AppError, ErrorCode, ForbiddenError
from app.db.base import utcnow
from app.models.knowledge import KBMember, KnowledgeBase
from app.models.qa import CitationSnapshot, QARun
from app.models.ticket import Notification, Ticket, TicketAttachment, TicketMessage
from app.models.user import User, UserRole

ACTIVE_STATUSES = ("pending", "replied")
TERMINAL_STATUSES = ("closed", "cancelled")
STATUS_LABELS = {
    "pending": "待处理",
    "replied": "已回复",
    "closed": "已关闭",
    "cancelled": "已取消",
}
SOURCE_LABELS = {"auto": "AI 转人工", "manual": "手动创建"}
NOTIFICATION_LABELS = {
    "ticket_created": "新工单待处理",
    "agent_replied": "客服已回复",
    "ticket_closed": "工单已关闭",
    "ticket_cancelled": "工单已取消",
}


def is_global_admin(current_user: CurrentUser) -> bool:
    return current_user.has_role("global_admin")


def can_reply(current_user: CurrentUser) -> bool:
    return current_user.capabilities.get("ticket_reply", False)


def can_read_all(current_user: CurrentUser) -> bool:
    return current_user.capabilities.get("ticket_read_all", False)


def can_view_internal(current_user: CurrentUser) -> bool:
    return can_read_all(current_user)


def ticket_visibility(query: Select[Any], current_user: CurrentUser) -> Select[Any]:
    if can_read_all(current_user):
        return query
    return query.where(Ticket.creator_user_id == current_user.user.id)


def accessible_knowledge_bases(db: Session, current_user: CurrentUser) -> list[KnowledgeBase]:
    if is_global_admin(current_user):
        return list(
            db.execute(
                select(KnowledgeBase)
                .where(KnowledgeBase.status == "active")
                .order_by(KnowledgeBase.name)
            )
            .scalars()
            .all()
        )
    return list(
        db.execute(
            select(KnowledgeBase)
            .join(KBMember, KBMember.knowledge_base_id == KnowledgeBase.id)
            .where(
                KBMember.user_id == current_user.user.id,
                KnowledgeBase.status == "active",
            )
            .order_by(KnowledgeBase.name)
        )
        .scalars()
        .all()
    )


def ensure_kb_access(
    db: Session, current_user: CurrentUser, knowledge_base_id: int
) -> KnowledgeBase:
    kb = db.get(KnowledgeBase, knowledge_base_id)
    if kb is None:
        raise AppError(ErrorCode.NOT_FOUND, "知识库不存在")
    if kb.status != "active":
        raise AppError(ErrorCode.KB_RECYCLED)
    if is_global_admin(current_user):
        return kb
    member = db.execute(
        select(KBMember.id).where(
            KBMember.knowledge_base_id == kb.id,
            KBMember.user_id == current_user.user.id,
        )
    ).scalar_one_or_none()
    if member is None:
        raise ForbiddenError("无权访问该知识库")
    return kb


def get_visible_ticket(db: Session, current_user: CurrentUser, ticket_id: int) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise AppError(ErrorCode.NOT_FOUND, "工单不存在")
    if not can_read_all(current_user) and ticket.creator_user_id != current_user.user.id:
        raise AppError(ErrorCode.NOT_FOUND, "工单不存在")
    return ticket


def _names(db: Session, user_ids: set[int]) -> dict[int, User]:
    if not user_ids:
        return {}
    users = db.execute(select(User).where(User.id.in_(user_ids))).scalars().all()
    return {user.id: user for user in users}


def _last_message(db: Session, ticket_id: int, include_internal: bool) -> TicketMessage | None:
    query = select(TicketMessage).where(TicketMessage.ticket_id == ticket_id)
    if not include_internal:
        query = query.where(TicketMessage.internal.is_(False))
    return db.execute(
        query.order_by(TicketMessage.created_at.desc(), TicketMessage.id.desc()).limit(1)
    ).scalar_one_or_none()


def _unread_ticket_ids(db: Session, user_id: int, ticket_ids: list[int]) -> set[int]:
    if not ticket_ids:
        return set()
    rows = db.execute(
        select(Notification.ticket_id)
        .where(
            Notification.user_id == user_id,
            Notification.ticket_id.in_(ticket_ids),
            Notification.read_at.is_(None),
        )
        .distinct()
    ).scalars()
    return {ticket_id for ticket_id in rows if ticket_id is not None}


def serialize_ticket(
    db: Session,
    ticket: Ticket,
    current_user: CurrentUser,
    *,
    unread_ids: set[int] | None = None,
) -> dict[str, Any]:
    creator = db.get(User, ticket.creator_user_id)
    last_message = _last_message(db, ticket.id, can_view_internal(current_user))
    unread = (
        ticket.id in unread_ids
        if unread_ids is not None
        else bool(_unread_ticket_ids(db, current_user.user.id, [ticket.id]))
    )
    return {
        "id": ticket.id,
        "subject": ticket.subject,
        "question": ticket.question,
        "status": ticket.status,
        "status_label": STATUS_LABELS.get(ticket.status, ticket.status),
        "source": ticket.source,
        "source_label": SOURCE_LABELS.get(ticket.source, ticket.source),
        "creator_user_id": ticket.creator_user_id,
        "creator_name": creator.name if creator else "未知用户",
        "creator_avatar_key": creator.avatar_key if creator else None,
        "knowledge_base_id": ticket.knowledge_base_id,
        "knowledge_base_name": ticket.knowledge_base_name,
        "qa_run_id": ticket.qa_run_id,
        "reason": ticket.reason,
        "scope_text": ticket.scope_text,
        "closed_at": ticket.closed_at,
        "cancelled_at": ticket.cancelled_at,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
        "last_message_preview": (
            last_message.body[:120] if last_message else ticket.question[:120]
        ),
        "last_message_at": last_message.created_at if last_message else ticket.created_at,
        "has_unread_notification": unread,
    }


def serialize_ticket_list(
    db: Session, tickets: list[Ticket], current_user: CurrentUser
) -> list[dict[str, Any]]:
    unread_ids = _unread_ticket_ids(db, current_user.user.id, [ticket.id for ticket in tickets])
    creators = _names(db, {ticket.creator_user_id for ticket in tickets})
    items: list[dict[str, Any]] = []
    for ticket in tickets:
        creator = creators.get(ticket.creator_user_id)
        last_message = _last_message(db, ticket.id, can_view_internal(current_user))
        items.append(
            {
                "id": ticket.id,
                "subject": ticket.subject,
                "question": ticket.question,
                "status": ticket.status,
                "status_label": STATUS_LABELS.get(ticket.status, ticket.status),
                "source": ticket.source,
                "source_label": SOURCE_LABELS.get(ticket.source, ticket.source),
                "creator_user_id": ticket.creator_user_id,
                "creator_name": creator.name if creator else "未知用户",
                "creator_avatar_key": creator.avatar_key if creator else None,
                "knowledge_base_id": ticket.knowledge_base_id,
                "knowledge_base_name": ticket.knowledge_base_name,
                "qa_run_id": ticket.qa_run_id,
                "reason": ticket.reason,
                "scope_text": ticket.scope_text,
                "created_at": ticket.created_at,
                "updated_at": ticket.updated_at,
                "last_message_preview": (
                    last_message.body[:120] if last_message else ticket.question[:120]
                ),
                "last_message_at": last_message.created_at if last_message else ticket.created_at,
                "has_unread_notification": ticket.id in unread_ids,
            }
        )
    return items


def serialize_message(
    db: Session, message: TicketMessage, sender: User | None = None
) -> dict[str, Any]:
    sender = sender or (db.get(User, message.sender_user_id) if message.sender_user_id else None)
    attachments = (
        db.execute(
            select(TicketAttachment)
            .where(TicketAttachment.ticket_message_id == message.id)
            .order_by(TicketAttachment.id)
        )
        .scalars()
        .all()
    )
    return {
        "id": message.id,
        "ticket_id": message.ticket_id,
        "qa_run_id": message.qa_run_id,
        "sender_user_id": message.sender_user_id,
        "sender_name": sender.name if sender else "系统",
        "sender_avatar_key": sender.avatar_key if sender else None,
        "sender_roles": [],
        "body": message.body,
        "internal": message.internal,
        "created_at": message.created_at,
        "attachments": [
            {
                "id": item.id,
                "file_name": item.file_name,
                "file_size_bytes": item.file_size_bytes,
                "content_type": item.content_type,
                "has_file": bool(item.file_key),
            }
            for item in attachments
        ],
    }


def permissions_for(ticket: Ticket, current_user: CurrentUser) -> dict[str, bool]:
    active = ticket.status in ACTIVE_STATUSES
    is_creator = ticket.creator_user_id == current_user.user.id
    agent = can_reply(current_user)
    return {
        "can_reply": bool(active and agent),
        "can_close": bool(active and agent),
        "can_cancel": bool(active and is_creator),
        "can_add_message": bool(active and (is_creator or agent)),
        "can_add_attachment": bool(active and (is_creator or agent)),
        "can_view_internal": can_view_internal(current_user),
    }


def ticket_detail(db: Session, ticket: Ticket, current_user: CurrentUser) -> dict[str, Any]:
    data = serialize_ticket(db, ticket, current_user)
    creator = db.get(User, ticket.creator_user_id)
    creator_roles = (
        list(
            db.execute(select(UserRole.role_code).where(UserRole.user_id == ticket.creator_user_id))
            .scalars()
            .all()
        )
        if creator
        else []
    )
    data["creator"] = (
        {
            "id": creator.id,
            "name": creator.name,
            "email": creator.email,
            "phone": creator.phone,
            "avatar_key": creator.avatar_key,
            "status": creator.status,
            "roles": creator_roles,
        }
        if creator
        else None
    )
    context = None
    if can_read_all(current_user) and creator:
        scope = (
            db.execute(
                select(KnowledgeBase.name)
                .join(KBMember, KBMember.knowledge_base_id == KnowledgeBase.id)
                .where(KBMember.user_id == creator.id, KnowledgeBase.status == "active")
            )
            .scalars()
            .all()
        )
        context = {"roles": creator_roles, "knowledge_bases": list(scope)}
    data["creator_context"] = context
    data["citations"] = serialize_citations(
        db,
        db.execute(
            select(CitationSnapshot)
            .where(CitationSnapshot.ticket_id == ticket.id)
            .order_by(CitationSnapshot.id)
        )
        .scalars()
        .all(),
    )
    related = []
    if can_read_all(current_user):
        related = list(
            db.execute(
                select(Ticket)
                .where(
                    Ticket.creator_user_id == ticket.creator_user_id,
                    Ticket.id != ticket.id,
                )
                .order_by(Ticket.updated_at.desc())
                .limit(4)
            )
            .scalars()
            .all()
        )
    data["related_tickets"] = serialize_ticket_list(db, related, current_user) if related else []
    data["permissions"] = permissions_for(ticket, current_user)
    data["message_count"] = int(
        db.execute(
            select(func.count(TicketMessage.id)).where(TicketMessage.ticket_id == ticket.id)
        ).scalar_one()
    )
    return data


def serialize_citations(db: Session, rows: list[CitationSnapshot]) -> list[dict[str, Any]]:
    return [
        {
            "id": row.id,
            "document_id": row.document_id,
            "doc_title": row.doc_title,
            "knowledge_base_id": row.knowledge_base_id,
            "knowledge_base_name": row.knowledge_base_name,
            "section_title": row.section_title,
            "page": row.page,
            "snippet": row.snippet,
            "doc_version": row.doc_version,
            "owner_name": row.owner_name,
            "doc_status_at_capture": row.doc_status_at_capture,
            "doc_updated_at": row.doc_updated_at,
            "captured_at": row.captured_at,
        }
        for row in rows
    ]


def notify_agents(
    db: Session,
    ticket: Ticket,
    event_type: str,
    *,
    exclude_user_id: int | None = None,
) -> None:
    rows = db.execute(
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .where(
            UserRole.role_code == "agent",
            User.status == "active",
            User.id != (exclude_user_id or 0),
        )
        .distinct()
    ).scalars()
    for user_id in rows:
        db.add(Notification(user_id=user_id, ticket_id=ticket.id, event_type=event_type))


def notify_creator(db: Session, ticket: Ticket, event_type: str) -> None:
    db.add(
        Notification(
            user_id=ticket.creator_user_id,
            ticket_id=ticket.id,
            event_type=event_type,
        )
    )


def add_initial_message(db: Session, ticket: Ticket, body: str) -> TicketMessage:
    message = TicketMessage(
        ticket_id=ticket.id,
        sender_user_id=ticket.creator_user_id,
        body=body,
        internal=False,
    )
    db.add(message)
    return message


def create_ticket(
    db: Session,
    current_user: CurrentUser,
    *,
    subject: str,
    question: str,
    knowledge_base_id: int | None = None,
    qa_run_id: int | None = None,
    reason: str = "manual",
    scope_text: str = "",
    source: str = "manual",
) -> tuple[Ticket, bool]:
    """创建工单；自动建单在 24 小时内合并相似问题。返回 (ticket, merged)。"""
    kb: KnowledgeBase | None = None
    if knowledge_base_id is not None:
        kb = ensure_kb_access(db, current_user, knowledge_base_id)

    run: QARun | None = None
    if qa_run_id is not None:
        run = db.get(QARun, qa_run_id)
        if run is None or run.user_id != current_user.user.id:
            raise AppError(ErrorCode.NOT_FOUND, "问答记录不存在")

    if source == "auto":
        cutoff = utcnow() - timedelta(hours=24)
        candidates = (
            db.execute(
                select(Ticket)
                .where(
                    Ticket.creator_user_id == current_user.user.id,
                    Ticket.source == "auto",
                    Ticket.status.in_(ACTIVE_STATUSES),
                    Ticket.created_at >= cutoff,
                )
                .order_by(Ticket.updated_at.desc())
                .limit(10)
            )
            .scalars()
            .all()
        )
        normalized = _normalize(question)
        for candidate in candidates:
            existing = _normalize(candidate.question)
            if normalized == existing or (
                min(len(normalized), len(existing)) >= 8
                and (normalized in existing or existing in normalized)
            ):
                db.add(
                    TicketMessage(
                        ticket_id=candidate.id,
                        qa_run_id=run.id if run else None,
                        sender_user_id=current_user.user.id,
                        body=question,
                    )
                )
                candidate.updated_at = utcnow()
                db.flush()
                return candidate, True

    if not scope_text:
        scope_names = [item.name for item in accessible_knowledge_bases(db, current_user)[:3]]
        scope_text = "、".join(scope_names)[:255]

    ticket = Ticket(
        subject=subject[:255],
        question=question,
        status="pending",
        source=source,
        creator_user_id=current_user.user.id,
        knowledge_base_id=kb.id if kb else None,
        knowledge_base_name=kb.name if kb else "",
        qa_run_id=run.id if run else None,
        reason=reason[:80],
        scope_text=scope_text[:255],
    )
    db.add(ticket)
    db.flush()
    add_initial_message(db, ticket, question)
    notify_agents(db, ticket, "ticket_created", exclude_user_id=current_user.user.id)

    if run is not None:
        snapshots = (
            db.execute(select(CitationSnapshot).where(CitationSnapshot.qa_run_id == run.id))
            .scalars()
            .all()
        )
        for snapshot in snapshots:
            db.add(
                CitationSnapshot(
                    qa_run_id=run.id,
                    ticket_id=ticket.id,
                    document_id=snapshot.document_id,
                    doc_title=snapshot.doc_title,
                    knowledge_base_id=snapshot.knowledge_base_id,
                    knowledge_base_name=snapshot.knowledge_base_name,
                    section_title=snapshot.section_title,
                    page=snapshot.page,
                    snippet=snapshot.snippet,
                    doc_version=snapshot.doc_version,
                    owner_name=snapshot.owner_name,
                    doc_status_at_capture=snapshot.doc_status_at_capture,
                    doc_updated_at=snapshot.doc_updated_at,
                    captured_at=snapshot.captured_at,
                )
            )
    db.flush()
    return ticket, False


def add_message(
    db: Session,
    ticket: Ticket,
    current_user: CurrentUser,
    *,
    body: str,
    internal: bool,
) -> TicketMessage:
    if ticket.status in TERMINAL_STATUSES:
        raise AppError(ErrorCode.TICKET_TERMINAL)

    is_creator = ticket.creator_user_id == current_user.user.id
    agent = can_reply(current_user)
    if internal and not agent:
        raise ForbiddenError("仅客服可以添加内部备注")
    if not is_creator and not agent:
        raise ForbiddenError("无权回复该工单")

    message = TicketMessage(
        ticket_id=ticket.id,
        sender_user_id=current_user.user.id,
        body=body,
        internal=internal,
    )
    db.add(message)

    if agent and not internal and not is_creator:
        if ticket.status == "pending":
            ticket.status = "replied"
        notify_creator(db, ticket, "agent_replied")
    ticket.updated_at = utcnow()
    db.flush()
    return message


def cancel_ticket(db: Session, ticket: Ticket, current_user: CurrentUser) -> Ticket:
    if ticket.creator_user_id != current_user.user.id:
        raise ForbiddenError("只有创建人可以取消工单")
    if ticket.status == "cancelled":
        return ticket
    if ticket.status in TERMINAL_STATUSES:
        raise AppError(ErrorCode.TICKET_TERMINAL)
    ticket.status = "cancelled"
    ticket.cancelled_at = utcnow()
    notify_agents(db, ticket, "ticket_cancelled", exclude_user_id=current_user.user.id)
    db.flush()
    return ticket


def close_ticket(db: Session, ticket: Ticket, current_user: CurrentUser) -> Ticket:
    if not can_reply(current_user):
        raise ForbiddenError("仅客服可以关闭工单")
    if ticket.status in TERMINAL_STATUSES:
        raise AppError(ErrorCode.TICKET_TERMINAL)
    ticket.status = "closed"
    ticket.closed_at = utcnow()
    notify_creator(db, ticket, "ticket_closed")
    db.flush()
    return ticket


def add_attachment(
    db: Session,
    ticket: Ticket,
    current_user: CurrentUser,
    *,
    file_name: str,
    file_size_bytes: int | None,
    content_type: str | None,
    ticket_message_id: int | None,
) -> TicketAttachment:
    if ticket.status in TERMINAL_STATUSES:
        raise AppError(ErrorCode.TICKET_TERMINAL)
    is_creator = ticket.creator_user_id == current_user.user.id
    if not is_creator and not can_reply(current_user):
        raise ForbiddenError("无权添加工单附件")
    if ticket_message_id is not None:
        message = db.get(TicketMessage, ticket_message_id)
        if message is None or message.ticket_id != ticket.id:
            raise AppError(ErrorCode.NOT_FOUND, "消息不存在")
    attachment = TicketAttachment(
        ticket_id=ticket.id,
        ticket_message_id=ticket_message_id,
        uploader_user_id=current_user.user.id,
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        content_type=content_type,
        file_key=None,
    )
    db.add(attachment)
    db.flush()
    return attachment


def unread_notification_count(db: Session, user_id: int) -> int:
    return int(
        db.execute(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
            )
        ).scalar_one()
    )


def serialize_notification(db: Session, notification: Notification) -> dict[str, Any]:
    ticket = db.get(Ticket, notification.ticket_id) if notification.ticket_id else None
    return {
        "id": notification.id,
        "ticket_id": notification.ticket_id,
        "event_type": notification.event_type,
        "event_label": NOTIFICATION_LABELS.get(notification.event_type, "工单动态"),
        "ticket_subject": ticket.subject if ticket else "",
        "ticket_status": ticket.status if ticket else None,
        "read_at": notification.read_at,
        "created_at": notification.created_at,
    }


def notification_query(current_user: CurrentUser, unread_only: bool) -> Select[Any]:
    query = select(Notification).where(Notification.user_id == current_user.user.id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    return query.order_by(Notification.created_at.desc(), Notification.id.desc())


def mark_notifications_read(
    db: Session, current_user: CurrentUser, *, notification_ids: list[int] | None = None
) -> int:
    query = select(Notification).where(
        Notification.user_id == current_user.user.id,
        Notification.read_at.is_(None),
    )
    if notification_ids:
        query = query.where(Notification.id.in_(notification_ids))
    rows = db.execute(query).scalars().all()
    now = utcnow()
    for item in rows:
        item.read_at = now
    db.flush()
    return len(rows)


def ticket_query(current_user: CurrentUser) -> Select[Any]:
    return ticket_visibility(select(Ticket), current_user)


def normalize_question(text: str) -> str:
    return _normalize(text)


def _normalize(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", text.lower(), flags=re.UNICODE)


def build_ticket_filters(
    *,
    status: str | None,
    source: str | None,
    creator_user_id: int | None,
    knowledge_base_id: int | None,
    q: str | None,
) -> list[Any]:
    filters: list[Any] = []
    if status:
        filters.append(Ticket.status == status)
    if source:
        filters.append(Ticket.source == source)
    if creator_user_id:
        filters.append(Ticket.creator_user_id == creator_user_id)
    if knowledge_base_id:
        filters.append(Ticket.knowledge_base_id == knowledge_base_id)
    if q:
        like = f"%{q.strip()}%"
        filters.append(or_(Ticket.subject.like(like), Ticket.question.like(like)))
    return filters


def apply_filters(query: Select[Any], filters: list[Any]) -> Select[Any]:
    return query.where(and_(*filters)) if filters else query
