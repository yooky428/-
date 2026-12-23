from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ErrorCode, ForbiddenError, UnauthorizedError
from app.core.logging import get_logger
from app.core.permissions import derive_capabilities
from app.core.redis import get_redis
from app.core.security import AccessTokenClaims, decode_access_token
from app.db.session import get_db
from app.models.user import User, UserRole

logger = get_logger(__name__)

DbSession = Annotated[Session, Depends(get_db)]
bearer_scheme = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


@dataclass(frozen=True)
class CurrentUser:
    user: User
    roles: frozenset[str]

    def has_role(self, role: str) -> bool:
        return role in self.roles

    def has_any_role(self, *roles: str) -> bool:
        return any(role in self.roles for role in roles)

    @property
    def capabilities(self) -> dict[str, bool]:
        return derive_capabilities(self.roles)


def _is_token_revoked(jti: str) -> bool:
    """登出后的 access token 拒绝名单；Redis 不可用时降级为放行并记录告警。"""
    try:
        return bool(get_redis().exists(f"auth:denylist:{jti}"))
    except RedisError:
        logger.warning("token_denylist_unavailable", jti=jti)
        return False


def _load_current_user(db: Session, claims: AccessTokenClaims) -> CurrentUser:
    user = db.get(User, claims.user_id)
    if user is None:
        raise UnauthorizedError()

    if user.status == "disabled":
        raise AppError(ErrorCode.ACCOUNT_DISABLED)

    # 修改密码、禁用账号等操作递增 token_version，旧 access token 立即失效。
    if user.token_version != claims.token_version:
        raise UnauthorizedError()

    if _is_token_revoked(claims.jti):
        raise UnauthorizedError()

    role_codes = set(
        db.execute(select(UserRole.role_code).where(UserRole.user_id == user.id)).scalars().all()
    )
    return CurrentUser(user=user, roles=frozenset(role_codes))


def get_current_user(credentials: BearerCredentials, db: DbSession) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError()
    claims = decode_access_token(credentials.credentials)
    return _load_current_user(db, claims)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def require_roles(*required_roles: str) -> Callable[[CurrentUser], CurrentUser]:
    """角色依赖工厂；全局管理员默认满足管理类角色要求。"""

    required = frozenset(required_roles)

    def dependency(current_user: CurrentUserDep) -> CurrentUser:
        if required and not (required & current_user.roles):
            raise ForbiddenError()
        return current_user

    return dependency


def require_capability(capability: str) -> Callable[[CurrentUser], CurrentUser]:
    def dependency(current_user: CurrentUserDep) -> CurrentUser:
        if not current_user.capabilities.get(capability, False):
            raise ForbiddenError()
        return current_user

    return dependency
