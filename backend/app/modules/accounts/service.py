"""账号与全局角色管理。"""

from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.context import get_request_id
from app.core.exceptions import AppError, ErrorCode
from app.core.security import hash_password
from app.db.base import utcnow
from app.models.audit import AuditLog
from app.models.knowledge import KBMember, KnowledgeBase
from app.models.user import User, UserRole
from app.modules.auth import service as auth_service

ROLE_ORDER = {"global_admin": 0, "kb_admin": 1, "agent": 2, "user": 3}
ALLOWED_ROLES = frozenset(ROLE_ORDER)


def _sort_roles(roles: list[str]) -> list[str]:
    return sorted(set(roles), key=lambda role: ROLE_ORDER.get(role, 99))


def _record_audit(
    db: Session,
    current_user: CurrentUser,
    *,
    action: str,
    target: User,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=current_user.user.id,
            action=action,
            entity_type="user",
            entity_id=target.id,
            before_json=before,
            after_json=after,
            request_id=get_request_id(),
        )
    )


def _role_map(db: Session, user_ids: list[int]) -> dict[int, list[str]]:
    if not user_ids:
        return {}
    mapping: dict[int, list[str]] = {user_id: [] for user_id in user_ids}
    rows = db.execute(
        select(UserRole.user_id, UserRole.role_code).where(UserRole.user_id.in_(user_ids))
    ).all()
    for user_id, role_code in rows:
        mapping.setdefault(user_id, []).append(role_code)
    return {user_id: _sort_roles(roles) for user_id, roles in mapping.items()}


def _membership_map(
    db: Session, user_ids: list[int]
) -> dict[int, list[tuple[KBMember, KnowledgeBase]]]:
    if not user_ids:
        return {}
    rows = db.execute(
        select(KBMember, KnowledgeBase)
        .join(KnowledgeBase, KnowledgeBase.id == KBMember.knowledge_base_id)
        .where(
            KBMember.user_id.in_(user_ids),
            KnowledgeBase.status == "active",
        )
        .order_by(KnowledgeBase.name)
    ).all()
    mapping: dict[int, list[tuple[KBMember, KnowledgeBase]]] = {user_id: [] for user_id in user_ids}
    for member, kb in rows:
        mapping.setdefault(member.user_id, []).append((member, kb))
    return mapping


def serialize_accounts(
    db: Session,
    users: list[User],
    current_user: CurrentUser,
    *,
    include_memberships: bool = False,
) -> list[dict[str, Any]]:
    if not users:
        return []
    ids = [user.id for user in users]
    roles = _role_map(db, ids)
    memberships = _membership_map(db, ids)

    result: list[dict[str, Any]] = []
    for user in users:
        user_memberships = memberships.get(user.id, [])
        item: dict[str, Any] = {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
            "avatar_key": user.avatar_key,
            "status": user.status,
            "roles": roles.get(user.id, []),
            "knowledge_base_count": len(user_memberships),
            "admin_knowledge_base_count": sum(
                1 for member, _ in user_memberships if member.is_admin
            ),
            "disabled_at": user.disabled_at,
            "disabled_by_user_id": user.disabled_by_user_id,
            "is_self": user.id == current_user.user.id,
            "created_at": user.created_at,
            "updated_at": user.updated_at,
        }
        if include_memberships:
            item["knowledge_base_memberships"] = [
                {
                    "knowledge_base_id": kb.id,
                    "knowledge_base_name": kb.name,
                    "is_admin": member.is_admin,
                    "joined_at": member.joined_at,
                }
                for member, kb in user_memberships
            ]
        result.append(item)
    return result


def serialize_account(db: Session, user: User, current_user: CurrentUser) -> dict[str, Any]:
    return serialize_accounts(db, [user], current_user, include_memberships=True)[0]


def get_account(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise AppError(ErrorCode.NOT_FOUND, "账号不存在")
    return user


def list_accounts_query(
    *,
    q: str | None,
    role_code: str | None,
    status: str | None,
) -> Select[Any]:
    query = select(User)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(User.name.like(pattern), User.email.like(pattern)))
    if role_code:
        if role_code not in ALLOWED_ROLES:
            raise AppError(ErrorCode.INVALID_REQUEST, "全局角色不合法")
        query = query.where(
            User.id.in_(select(UserRole.user_id).where(UserRole.role_code == role_code))
        )
    if status:
        if status not in ("active", "disabled"):
            raise AppError(ErrorCode.INVALID_REQUEST, "账号状态不合法")
        query = query.where(User.status == status)
    return query.order_by(User.created_at.desc(), User.id.desc())


def _active_global_admin_ids(db: Session) -> set[int]:
    return set(
        db.execute(
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .where(
                UserRole.role_code == "global_admin",
                User.status == "active",
            )
            .distinct()
        ).scalars()
    )


def _ensure_admin_remains(db: Session, target_id: int) -> None:
    """移除/禁用目标后仍须至少保留一名 active 的 global_admin。"""
    remaining = _active_global_admin_ids(db) - {target_id}
    if not remaining:
        raise AppError(ErrorCode.LAST_ADMIN_REQUIRED, "不能移除或禁用最后一个全局管理员")


def _email_taken(db: Session, email: str) -> bool:
    return (
        db.execute(
            select(User.id).where(func.lower(User.email) == email.lower())
        ).scalar_one_or_none()
        is not None
    )


def create_account(
    db: Session,
    current_user: CurrentUser,
    *,
    name: str,
    email: str,
    password: str,
    role_codes: list[str],
) -> User:
    if _email_taken(db, email):
        raise AppError(
            ErrorCode.DUPLICATE_EMAIL,
            details=[{"field": "email", "reason": "邮箱已存在"}],
        )

    user = User(
        name=name,
        email=email.lower(),
        password_hash=hash_password(password),
        status="active",
        token_version=0,
    )
    db.add(user)
    try:
        db.flush()
        for role_code in _sort_roles(role_codes):
            db.add(UserRole(user_id=user.id, role_code=role_code))
        _record_audit(
            db,
            current_user,
            action="account.create",
            target=user,
            after={"email": user.email, "roles": _sort_roles(role_codes)},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            ErrorCode.DUPLICATE_EMAIL,
            details=[{"field": "email", "reason": "邮箱已存在"}],
        ) from exc
    db.refresh(user)
    return user


def replace_roles(
    db: Session, current_user: CurrentUser, user: User, role_codes: list[str]
) -> User:
    roles = _sort_roles(role_codes)
    before_roles = _role_map(db, [user.id]).get(user.id, [])
    if "global_admin" in before_roles and "global_admin" not in roles:
        _ensure_admin_remains(db, user.id)

    db.execute(UserRole.__table__.delete().where(UserRole.user_id == user.id))
    for role_code in roles:
        db.add(UserRole(user_id=user.id, role_code=role_code))
    _record_audit(
        db,
        current_user,
        action="account.roles.update",
        target=user,
        before={"roles": before_roles},
        after={"roles": roles},
    )
    db.commit()
    db.refresh(user)
    return user


def update_status(db: Session, current_user: CurrentUser, user: User, status: str) -> User:
    if user.status == status:
        return user

    if status == "disabled":
        if user.id == current_user.user.id:
            raise AppError(ErrorCode.LAST_ADMIN_REQUIRED, "不能禁用当前登录账号")
        user_roles = _role_map(db, [user.id]).get(user.id, [])
        if "global_admin" in user_roles:
            _ensure_admin_remains(db, user.id)
        before = {"status": user.status}
        user.status = "disabled"
        user.disabled_at = utcnow()
        user.disabled_by_user_id = current_user.user.id
        # 旧 access token 立即失效。
        user.token_version += 1
        _record_audit(
            db,
            current_user,
            action="account.disable",
            target=user,
            before=before,
            after={"status": user.status},
        )
        db.commit()
        auth_service.revoke_user_sessions(user.id)
    else:
        before = {"status": user.status}
        user.status = "active"
        user.disabled_at = None
        user.disabled_by_user_id = None
        _record_audit(
            db,
            current_user,
            action="account.enable",
            target=user,
            before=before,
            after={"status": user.status},
        )
        db.commit()

    db.refresh(user)
    return user


def reset_password(db: Session, current_user: CurrentUser, user: User, new_password: str) -> None:
    user.password_hash = hash_password(new_password)
    user.token_version += 1
    _record_audit(
        db,
        current_user,
        action="account.password.reset",
        target=user,
        after={"token_version": user.token_version},
    )
    db.commit()
    auth_service.revoke_user_sessions(user.id)
