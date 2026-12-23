import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import TokenExpiredError, UnauthorizedError

_settings = get_settings()
_password_hash = PasswordHash.recommended()


@dataclass(frozen=True)
class AccessTokenClaims:
    user_id: int
    jti: str
    token_version: int
    expires_at: datetime


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:
        # 摘要损坏或算法不匹配时按验证失败处理，不泄露内部错误。
        return False


def create_access_token(user_id: int, token_version: int) -> tuple[str, int]:
    """返回 (JWT, 有效秒数)。角色不写入 token，权限每次从数据库计算。"""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_in = settings.access_token_seconds
    payload = {
        "sub": str(user_id),
        "jti": secrets.token_hex(16),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "type": "access",
        "ver": token_version,
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str) -> AccessTokenClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "jti", "exp", "iat", "type", "ver"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError() from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError() from exc

    if payload.get("type") != "access":
        raise UnauthorizedError()

    try:
        user_id = int(payload["sub"])
        token_version = int(payload["ver"])
        jti = str(payload["jti"])
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
    except (KeyError, TypeError, ValueError) as exc:
        raise UnauthorizedError() from exc

    return AccessTokenClaims(
        user_id=user_id,
        jti=jti,
        token_version=token_version,
        expires_at=expires_at,
    )


def generate_refresh_token() -> str:
    """不透明随机串，只在服务端与 HttpOnly Cookie 中出现。"""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Redis 中只保存刷新令牌摘要。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
