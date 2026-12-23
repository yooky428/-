import math
from datetime import timedelta
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.context import get_request_id
from app.core.exceptions import AppError, ErrorCode, ForbiddenError
from app.db.base import utcnow
from app.models.audit import AuditLog
from app.models.document import Document
from app.models.knowledge import KBMember, KnowledgeBase
from app.models.user import User, UserRole

RECYCLE_DAYS = 30
SCOPES = ("managed", "accessible")
STATUSES = ("active", "recycled")


def is_global_admin(current_user: CurrentUser) -> bool:
    return current_user.has_role("global_admin")


def can_create(current_user: CurrentUser) -> bool:
    return current_user.capabilities.get("kb_create", False)


def get_membership(db: Session, knowledge_base_id: int, user_id: int) -> KBMember | None:
    return db.execute(
        select(KBMember).where(
            KBMember.knowledge_base_id == knowledge_base_id,
            KBMember.user_id == user_id,
        )
    ).scalar_one_or_none()


def can_manage(db: Session, current_user: CurrentUser, kb: KnowledgeBase) -> bool:
    if is_global_admin(current_user):
        return True
    if not current_user.has_role("kb_admin"):
        return False
    member = get_membership(db, kb.id, current_user.user.id)
    return bool(member and member.is_admin)


def get_knowledge_base(db: Session, knowledge_base_id: int) -> KnowledgeBase:
    kb = db.get(KnowledgeBase, knowledge_base_id)
    if kb is None:
        raise AppError(ErrorCode.NOT_FOUND, "知识库不存在")
    return kb


def ensure_active_kb(db: Session, knowledge_base_id: int) -> KnowledgeBase:
    kb = get_knowledge_base(db, knowledge_base_id)
    if kb.status != "active":
        raise AppError(ErrorCode.KB_RECYCLED)
    return kb


def ensure_manageable(db: Session, current_user: CurrentUser, kb: KnowledgeBase) -> None:
    if not can_manage(db, current_user, kb):
        raise ForbiddenError("没有该知识库的管理权限")


def ensure_manageable_active(
    db: Session, current_user: CurrentUser, knowledge_base_id: int
) -> KnowledgeBase:
    kb = ensure_active_kb(db, knowledge_base_id)
    ensure_manageable(db, current_user, kb)
    return kb


def ensure_visible(db: Session, current_user: CurrentUser, knowledge_base_id: int) -> KnowledgeBase:
    kb = get_knowledge_base(db, knowledge_base_id)
    if is_global_admin(current_user):
        return kb
    member = get_membership(db, kb.id, current_user.user.id)
    if member is None:
        raise AppError(ErrorCode.NOT_FOUND, "知识库不存在")
    # 回收站中的知识库只对管理者可见。
    if kb.status != "active" and not can_manage(db, current_user, kb):
        raise AppError(ErrorCode.NOT_FOUND, "知识库不存在")
    return kb


def list_scope_query(
    db: Session, current_user: CurrentUser, scope: str, status: str
) -> Select[Any]:
    if scope == "managed":
        if not (is_global_admin(current_user) or current_user.has_role("kb_admin")):
            raise ForbiddenError("没有知识库管理权限")
        query = select(KnowledgeBase).where(KnowledgeBase.status == status)
        if is_global_admin(current_user):
            return query
        return query.join(KBMember, KBMember.knowledge_base_id == KnowledgeBase.id).where(
            KBMember.user_id == current_user.user.id,
            KBMember.is_admin.is_(True),
        )

    if status != "active":
        raise AppError(ErrorCode.VALIDATION_ERROR, "可访问范围不能查询回收站")
    if is_global_admin(current_user):
        return select(KnowledgeBase).where(KnowledgeBase.status == "active")
    return (
        select(KnowledgeBase)
        .join(KBMember, KBMember.knowledge_base_id == KnowledgeBase.id)
        .where(
            KBMember.user_id == current_user.user.id,
            KnowledgeBase.status == "active",
        )
    )


def _load_users(db: Session, user_ids: set[int]) -> dict[int, User]:
    if not user_ids:
        return {}
    rows = db.execute(select(User).where(User.id.in_(user_ids))).scalars().all()
    return {user.id: user for user in rows}


def _counts(db: Session, kb_ids: list[int]) -> tuple[dict[int, int], dict[int, int]]:
    if not kb_ids:
        return {}, {}
    doc_rows = db.execute(
        select(Document.knowledge_base_id, func.count(Document.id))
        .where(Document.knowledge_base_id.in_(kb_ids))
        .group_by(Document.knowledge_base_id)
    ).all()
    member_rows = db.execute(
        select(KBMember.knowledge_base_id, func.count(KBMember.id))
        .where(KBMember.knowledge_base_id.in_(kb_ids))
        .group_by(KBMember.knowledge_base_id)
    ).all()
    return (
        {kb_id: int(count) for kb_id, count in doc_rows},
        {kb_id: int(count) for kb_id, count in member_rows},
    )


def _remaining_days(purge_at: Any) -> int | None:
    if purge_at is None:
        return None
    seconds = (purge_at - utcnow()).total_seconds()
    return max(0, math.ceil(seconds / 86400))


def serialize_knowledge_bases(
    db: Session, knowledge_bases: list[KnowledgeBase], current_user: CurrentUser
) -> list[dict[str, Any]]:
    if not knowledge_bases:
        return []
    ids = [kb.id for kb in knowledge_bases]
    doc_counts, member_counts = _counts(db, ids)
    users = _load_users(
        db,
        {kb.created_by_user_id for kb in knowledge_bases}
        | {kb.deleted_by_user_id for kb in knowledge_bases if kb.deleted_by_user_id},
    )
    memberships: dict[int, KBMember] = {}
    if not is_global_admin(current_user):
        rows = db.execute(
            select(KBMember).where(
                KBMember.user_id == current_user.user.id,
                KBMember.knowledge_base_id.in_(ids),
            )
        ).scalars()
        memberships = {row.knowledge_base_id: row for row in rows}

    result: list[dict[str, Any]] = []
    for kb in knowledge_bases:
        membership = memberships.get(kb.id)
        is_admin = bool(membership and membership.is_admin)
        creator = users.get(kb.created_by_user_id)
        deletor = users.get(kb.deleted_by_user_id) if kb.deleted_by_user_id else None
        result.append(
            {
                "id": kb.id,
                "name": kb.name,
                "description": kb.description,
                "color": kb.color,
                "status": kb.status,
                "created_by_user_id": kb.created_by_user_id,
                "created_by_name": creator.name if creator else "已注销用户",
                "deleted_by_user_id": kb.deleted_by_user_id,
                "deleted_by_name": deletor.name if deletor else None,
                "deleted_at": kb.deleted_at,
                "purge_at": kb.purge_at,
                "remaining_days": _remaining_days(kb.purge_at),
                "document_count": doc_counts.get(kb.id, 0),
                "member_count": member_counts.get(kb.id, 0),
                "is_admin": is_admin or is_global_admin(current_user),
                "can_manage": can_manage(db, current_user, kb),
                "created_at": kb.created_at,
                "updated_at": kb.updated_at,
            }
        )
    return result


def serialize_knowledge_base(
    db: Session, kb: KnowledgeBase, current_user: CurrentUser
) -> dict[str, Any]:
    return serialize_knowledge_bases(db, [kb], current_user)[0]


def record_audit(
    db: Session,
    current_user: CurrentUser,
    *,
    action: str,
    entity_type: str,
    entity_id: int | None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=current_user.user.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before_json=before,
            after_json=after,
            request_id=get_request_id(),
        )
    )


def _name_taken(db: Session, name: str, exclude_id: int | None = None) -> bool:
    query = select(KnowledgeBase.id).where(KnowledgeBase.name == name)
    if exclude_id is not None:
        query = query.where(KnowledgeBase.id != exclude_id)
    return db.execute(query).scalar_one_or_none() is not None


def create_knowledge_base(
    db: Session,
    current_user: CurrentUser,
    *,
    name: str,
    description: str,
    color: str,
) -> KnowledgeBase:
    if not can_create(current_user):
        raise ForbiddenError("没有创建知识库的权限")
    if _name_taken(db, name):
        raise AppError(
            ErrorCode.DUPLICATE_KB_NAME,
            details=[{"field": "name", "reason": "知识库名称已存在"}],
        )
    kb = KnowledgeBase(
        name=name,
        description=description,
        color=color.upper(),
        status="active",
        created_by_user_id=current_user.user.id,
        version_epoch=1,
    )
    db.add(kb)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(ErrorCode.DUPLICATE_KB_NAME) from exc
    db.add(
        KBMember(
            knowledge_base_id=kb.id,
            user_id=current_user.user.id,
            is_admin=True,
        )
    )
    record_audit(
        db,
        current_user,
        action="kb.create",
        entity_type="knowledge_base",
        entity_id=kb.id,
        after={"name": kb.name, "description": kb.description, "color": kb.color},
    )
    db.commit()
    db.refresh(kb)
    return kb


def update_knowledge_base(
    db: Session,
    current_user: CurrentUser,
    kb: KnowledgeBase,
    *,
    name: str | None,
    description: str | None,
    color: str | None,
) -> KnowledgeBase:
    ensure_manageable(db, current_user, kb)
    if kb.status != "active":
        raise AppError(ErrorCode.KB_RECYCLED)
    before = {
        "name": kb.name,
        "description": kb.description,
        "color": kb.color,
    }
    if name is not None and name != kb.name:
        if _name_taken(db, name, kb.id):
            raise AppError(
                ErrorCode.DUPLICATE_KB_NAME,
                details=[{"field": "name", "reason": "知识库名称已存在"}],
            )
        kb.name = name
    if description is not None:
        kb.description = description
    if color is not None:
        kb.color = color.upper()
    kb.updated_at = utcnow()
    record_audit(
        db,
        current_user,
        action="kb.update",
        entity_type="knowledge_base",
        entity_id=kb.id,
        before=before,
        after={"name": kb.name, "description": kb.description, "color": kb.color},
    )
    db.commit()
    db.refresh(kb)
    return kb


def recycle_knowledge_base(
    db: Session,
    current_user: CurrentUser,
    kb: KnowledgeBase,
    *,
    confirm_name: str,
    reason: str,
) -> KnowledgeBase:
    ensure_manageable(db, current_user, kb)
    if kb.status != "active":
        raise AppError(ErrorCode.KB_RECYCLED)
    if confirm_name.strip() != kb.name:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            details=[{"field": "confirm_name", "reason": "输入的名称与知识库名称不一致"}],
        )
    now = utcnow()
    before = {"status": kb.status}
    kb.status = "recycled"
    kb.deleted_at = now
    kb.deleted_by_user_id = current_user.user.id
    kb.purge_at = now + timedelta(days=RECYCLE_DAYS)
    kb.version_epoch += 1
    kb.updated_at = now
    record_audit(
        db,
        current_user,
        action="kb.recycle",
        entity_type="knowledge_base",
        entity_id=kb.id,
        before=before,
        after={"status": kb.status, "reason": reason},
    )
    db.commit()
    db.refresh(kb)
    return kb


def restore_knowledge_base(
    db: Session, current_user: CurrentUser, kb: KnowledgeBase
) -> KnowledgeBase:
    ensure_manageable(db, current_user, kb)
    if kb.status != "recycled":
        raise AppError(ErrorCode.KB_NOT_RECYCLED)
    if kb.purge_at is not None and kb.purge_at <= utcnow():
        raise AppError(ErrorCode.RECYCLE_EXPIRED)
    kb.status = "active"
    kb.deleted_at = None
    kb.deleted_by_user_id = None
    kb.purge_at = None
    kb.version_epoch += 1
    kb.updated_at = utcnow()
    record_audit(
        db,
        current_user,
        action="kb.restore",
        entity_type="knowledge_base",
        entity_id=kb.id,
        after={"status": kb.status},
    )
    db.commit()
    db.refresh(kb)
    return kb


def _role_codes(db: Session, user_ids: set[int]) -> dict[int, list[str]]:
    if not user_ids:
        return {}
    rows = db.execute(
        select(UserRole.user_id, UserRole.role_code).where(UserRole.user_id.in_(user_ids))
    ).all()
    result: dict[int, list[str]] = {}
    for user_id, role_code in rows:
        result.setdefault(user_id, []).append(role_code)
    return result


def serialized_members(db: Session, members: list[KBMember]) -> list[dict[str, Any]]:
    users = _load_users(db, {member.user_id for member in members})
    roles = _role_codes(db, {member.user_id for member in members})
    items: list[dict[str, Any]] = []
    for member in members:
        user = users.get(member.user_id)
        items.append(
            {
                "user_id": member.user_id,
                "name": user.name if user else "已注销用户",
                "email": user.email if user else "",
                "avatar_key": user.avatar_key if user else None,
                "status": user.status if user else "disabled",
                "roles": sorted(roles.get(member.user_id, [])),
                "is_admin": member.is_admin,
                "joined_at": member.joined_at,
            }
        )
    return items


def list_members(db: Session, kb: KnowledgeBase, *, q: str = "") -> list[dict[str, Any]]:
    query = (
        select(KBMember)
        .join(User, User.id == KBMember.user_id)
        .where(KBMember.knowledge_base_id == kb.id)
    )
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(User.name.like(pattern), User.email.like(pattern)))
    members = db.execute(query.order_by(KBMember.is_admin.desc(), User.name)).scalars().all()
    return serialized_members(db, list(members))


def list_member_candidates(
    db: Session, kb: KnowledgeBase, *, q: str = "", limit: int = 50
) -> list[dict[str, Any]]:
    member_ids = select(KBMember.user_id).where(KBMember.knowledge_base_id == kb.id)
    query = select(User).where(User.status == "active", User.id.not_in(member_ids))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(User.name.like(pattern), User.email.like(pattern)))
    users = db.execute(query.order_by(User.name).limit(limit)).scalars().all()
    roles = _role_codes(db, {user.id for user in users})
    return [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "avatar_key": user.avatar_key,
            "status": user.status,
            "roles": sorted(roles.get(user.id, [])),
        }
        for user in users
    ]


def _has_role(db: Session, user_id: int, role: str) -> bool:
    return (
        db.execute(
            select(UserRole.id).where(UserRole.user_id == user_id, UserRole.role_code == role)
        ).scalar_one_or_none()
        is not None
    )


def _valid_admin_count(db: Session, kb_id: int, exclude_user_id: int | None = None) -> int:
    query = (
        select(func.count(KBMember.id))
        .join(User, User.id == KBMember.user_id)
        .join(UserRole, UserRole.user_id == User.id)
        .where(
            KBMember.knowledge_base_id == kb_id,
            KBMember.is_admin.is_(True),
            User.status == "active",
            UserRole.role_code == "kb_admin",
        )
    )
    if exclude_user_id is not None:
        query = query.where(KBMember.user_id != exclude_user_id)
    return int(db.execute(query).scalar_one())


def add_member(
    db: Session,
    current_user: CurrentUser,
    kb: KnowledgeBase,
    *,
    user_id: int,
    is_admin: bool,
) -> KBMember:
    target = db.get(User, user_id)
    if target is None:
        raise AppError(ErrorCode.NOT_FOUND, "用户不存在")
    if target.status != "active":
        raise AppError(ErrorCode.VALIDATION_ERROR, "不能添加已禁用账号")
    if get_membership(db, kb.id, user_id) is not None:
        raise AppError(ErrorCode.DUPLICATE_MEMBER)
    if is_admin and not _has_role(db, user_id, "kb_admin"):
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "设为知识库管理员前，目标账号必须拥有 kb_admin 角色",
            status_code=422,
        )
    member = KBMember(
        knowledge_base_id=kb.id,
        user_id=user_id,
        is_admin=is_admin,
    )
    db.add(member)
    record_audit(
        db,
        current_user,
        action="kb.member.add",
        entity_type="knowledge_base",
        entity_id=kb.id,
        after={"user_id": user_id, "is_admin": is_admin},
    )
    db.commit()
    db.refresh(member)
    return member


def update_member(
    db: Session,
    current_user: CurrentUser,
    kb: KnowledgeBase,
    member: KBMember,
    *,
    is_admin: bool,
) -> KBMember:
    changing_last_admin = (
        member.is_admin and not is_admin and _valid_admin_count(db, kb.id, member.user_id) == 0
    )
    if changing_last_admin and not is_global_admin(current_user):
        raise AppError(ErrorCode.LAST_ADMIN_REQUIRED)
    if is_admin and not _has_role(db, member.user_id, "kb_admin"):
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "设为知识库管理员前，目标账号必须拥有 kb_admin 角色",
            status_code=422,
        )
    member.is_admin = is_admin
    record_audit(
        db,
        current_user,
        action="kb.member.update",
        entity_type="knowledge_base",
        entity_id=kb.id,
        after={"user_id": member.user_id, "is_admin": is_admin},
    )
    db.commit()
    db.refresh(member)
    return member


def remove_member(
    db: Session,
    current_user: CurrentUser,
    kb: KnowledgeBase,
    member: KBMember,
) -> None:
    if (
        member.is_admin
        and _valid_admin_count(db, kb.id, member.user_id) == 0
        and not is_global_admin(current_user)
    ):
        raise AppError(ErrorCode.LAST_ADMIN_REQUIRED)
    db.delete(member)
    record_audit(
        db,
        current_user,
        action="kb.member.remove",
        entity_type="knowledge_base",
        entity_id=kb.id,
        before={"user_id": member.user_id, "is_admin": member.is_admin},
    )
    db.commit()


def get_member(db: Session, kb_id: int, user_id: int) -> KBMember:
    member = get_membership(db, kb_id, user_id)
    if member is None:
        raise AppError(ErrorCode.NOT_FOUND, "成员不存在")
    return member
