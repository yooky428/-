"""认证会话服务：刷新令牌轮换、登出撤销、CSRF 与登录限流。

refresh token 只以明文出现在 HttpOnly Cookie 中，Redis 仅保存 SHA-256 摘要。
单个用户同一时间只保留一个 refresh 会话（最新登录会踢掉旧会话）。
"""

import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from fastapi import Request
from redis.exceptions import RedisError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.core.security import (
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
)
from app.db.base import utcnow
from app.models.user import RememberToken, User, UserRole

logger = get_logger(__name__)

SESSION_PREFIX = "auth:refresh:session:"
USER_SESSION_PREFIX = "auth:refresh:user:"
DENYLIST_PREFIX = "auth:denylist:"

LOGIN_IP_LIMIT = 20
LOGIN_PAIR_LIMIT = 5
LOGIN_RATE_WINDOW_SECONDS = 60


def _refresh_ttl_seconds() -> int:
    return get_settings().refresh_token_days * 24 * 60 * 60


def _session_key(token_hash: str) -> str:
    return f"{SESSION_PREFIX}{token_hash}"


def _user_key(user_id: int) -> str:
    return f"{USER_SESSION_PREFIX}{user_id}"


def create_refresh_session(user_id: int) -> str:
    """为用户创建新的 refresh 会话，并撤销该用户此前的会话。"""
    redis = get_redis()
    token = generate_refresh_token()
    token_hash = hash_refresh_token(token)
    ttl = _refresh_ttl_seconds()

    pipeline = redis.pipeline()
    previous = redis.get(_user_key(user_id))
    if previous:
        pipeline.delete(_session_key(previous))
    pipeline.set(_user_key(user_id), token_hash, ex=ttl)
    pipeline.set(_session_key(token_hash), str(user_id), ex=ttl)
    pipeline.execute()
    return token


def rotate_refresh_session(token: str) -> tuple[int, str] | None:
    """校验并轮换 refresh token；旧 token 立即失效。

    返回 (user_id, 新 refresh token)，无效或检测到重放时返回 None。
    """
    redis = get_redis()
    token_hash = hash_refresh_token(token)
    raw_user_id = redis.get(_session_key(token_hash))
    if not raw_user_id:
        return None

    # 已轮换的 token 会留下 replay 标记，再次出现即视为重放。
    if raw_user_id.startswith("replay:"):
        try:
            user_id = int(raw_user_id.removeprefix("replay:"))
        except ValueError:
            return None

        current_hash = redis.get(_user_key(user_id))
        if current_hash:
            redis.delete(_session_key(current_hash))
        redis.delete(_user_key(user_id))
        logger.warning("refresh_token_replay_detected", user_id=user_id)
        return None

    try:
        user_id = int(raw_user_id)
    except ValueError:
        redis.delete(_session_key(token_hash))
        return None

    current_hash = redis.get(_user_key(user_id))
    if current_hash != token_hash:
        # 会话已被其他登录或刷新替换，旧 token 不再有效。
        if current_hash:
            redis.delete(_session_key(current_hash))
        redis.delete(_user_key(user_id))
        logger.warning("refresh_token_session_replaced", user_id=user_id)
        return None

    new_token = generate_refresh_token()
    new_hash = hash_refresh_token(new_token)
    ttl = _refresh_ttl_seconds()

    pipeline = redis.pipeline()
    pipeline.set(_session_key(token_hash), f"replay:{user_id}", ex=ttl)
    pipeline.set(_user_key(user_id), new_hash, ex=ttl)
    pipeline.set(_session_key(new_hash), str(user_id), ex=ttl)
    pipeline.execute()
    return user_id, new_token


def revoke_refresh_session(token: str | None) -> None:
    """撤销 refresh 会话；Redis 故障时降级为忽略，Cookie 仍会被清除。"""
    if not token:
        return

    redis = get_redis()
    token_hash = hash_refresh_token(token)
    try:
        raw_user_id = redis.get(_session_key(token_hash))
        pipeline = redis.pipeline()
        if raw_user_id:
            current_hash = redis.get(_user_key(raw_user_id))
            if current_hash == token_hash:
                pipeline.delete(_user_key(raw_user_id))
        pipeline.delete(_session_key(token_hash))
        pipeline.execute()
    except RedisError:
        logger.warning("refresh_revoke_unavailable")


def revoke_user_sessions(user_id: int) -> None:
    """撤销用户当前 refresh 会话；Redis 故障时降级为记录告警。

    账号禁用、密码重置还会递增 token_version，使既有 access token 和
    remember token 一并失效，因此这里只需清理当前 refresh 会话。
    """
    try:
        redis = get_redis()
        current_hash = redis.get(_user_key(user_id))
        pipeline = redis.pipeline()
        if current_hash and not str(current_hash).startswith("replay:"):
            pipeline.delete(_session_key(str(current_hash)))
        pipeline.delete(_user_key(user_id))
        pipeline.execute()
    except RedisError:
        logger.warning("refresh_revoke_user_unavailable", user_id=user_id)


def revoke_access_token(token: str | None) -> None:
    """把 access token 的 jti 写入拒绝名单，直到其自然过期。"""
    if not token:
        return

    try:
        claims = decode_access_token(token)
    except AppError:
        return

    ttl = int((claims.expires_at - datetime.now(UTC)).total_seconds())
    if ttl <= 0:
        return

    try:
        get_redis().setex(f"{DENYLIST_PREFIX}{claims.jti}", ttl, "1")
    except RedisError:
        logger.warning("access_denylist_unavailable", jti=claims.jti)


def check_request_origin(request: Request) -> None:
    """refresh / logout 的同源校验：Origin 或 Referer 必须为本站或白名单来源。"""
    candidate = request.headers.get("origin") or request.headers.get("referer")
    if not candidate:
        return

    parsed = urlparse(candidate)
    if not parsed.scheme or not parsed.netloc:
        raise AppError(ErrorCode.CSRF_FAILED)

    host = request.headers.get("host", "")
    if host and parsed.netloc.lower() == host.lower():
        return

    normalized = f"{parsed.scheme}://{parsed.netloc}".lower()
    allowed = {item.rstrip("/").lower() for item in get_settings().cors_origin_list}
    if normalized in allowed:
        return

    logger.warning("csrf_origin_rejected", origin=normalized, host=host)
    raise AppError(ErrorCode.CSRF_FAILED)


def _client_ip(request: Request) -> str:
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_login_rate_limit(request: Request, account: str) -> None:
    """Redis 固定窗口限流：同 IP 20 次/分钟，同 IP+账号 5 次/分钟。"""
    window = int(time.time() // LOGIN_RATE_WINDOW_SECONDS)
    ip = _client_ip(request)
    ip_key = f"auth:login:rate:ip:{ip}:{window}"
    pair_key = f"auth:login:rate:pair:{ip}:{account}:{window}"

    try:
        pipeline = get_redis().pipeline()
        pipeline.incr(ip_key)
        pipeline.expire(ip_key, LOGIN_RATE_WINDOW_SECONDS * 2)
        pipeline.incr(pair_key)
        pipeline.expire(pair_key, LOGIN_RATE_WINDOW_SECONDS * 2)
        ip_count, _, pair_count, _ = pipeline.execute()
    except RedisError:
        # 限流组件不可用时不阻断登录，由上层可用性监控处理。
        logger.warning("login_rate_limit_unavailable")
        return

    if int(ip_count) > LOGIN_IP_LIMIT or int(pair_count) > LOGIN_PAIR_LIMIT:
        raise AppError(ErrorCode.RATE_LIMITED)


def issue_remember_token(db: Session, user: User) -> tuple[str, int]:
    """签发“记住登录”令牌；数据库只保存摘要，默认 30 天有效。"""
    token = generate_refresh_token()
    ttl_seconds = get_settings().remember_token_days * 24 * 60 * 60
    now = utcnow()

    # 顺带清理该用户已过期的记录，避免表无限增长。
    db.execute(
        delete(RememberToken).where(
            RememberToken.user_id == user.id,
            RememberToken.expires_at <= now,
        )
    )
    db.add(
        RememberToken(
            user_id=user.id,
            token_hash=hash_refresh_token(token),
            user_token_version=user.token_version,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )
    )
    db.commit()
    return token, ttl_seconds


def resolve_remember_token(db: Session, token: str) -> User | None:
    """校验“记住登录”令牌并返回有效用户；失效记录会被清理。"""
    if not token:
        return None

    record = db.execute(
        select(RememberToken).where(RememberToken.token_hash == hash_refresh_token(token))
    ).scalar_one_or_none()
    if record is None:
        return None

    now = utcnow()
    if record.expires_at <= now:
        db.delete(record)
        db.commit()
        return None

    user = db.get(User, record.user_id)
    if user is None or user.status != "active" or user.token_version != record.user_token_version:
        db.delete(record)
        db.commit()
        return None

    record.last_used_at = now
    db.commit()
    return user


def revoke_remember_token(db: Session, token: str) -> None:
    """撤销单个“记住登录”令牌；重复撤销幂等。"""
    if not token:
        return

    record = db.execute(
        select(RememberToken).where(RememberToken.token_hash == hash_refresh_token(token))
    ).scalar_one_or_none()
    if record is not None:
        db.delete(record)
        db.commit()


def find_user_by_account(db: Session, account: str) -> User | None:
    """按邮箱或手机号查找用户；account 已由请求模型规范化。"""
    if "@" in account:
        statement = select(User).where(User.email == account)
    else:
        statement = select(User).where(User.phone == account)
    return db.execute(statement).scalar_one_or_none()


def get_roles(db: Session, user_id: int) -> list[str]:
    return list(
        db.execute(select(UserRole.role_code).where(UserRole.user_id == user_id)).scalars().all()
    )


def get_active_user(db: Session, user_id: int) -> User | None:
    user = db.get(User, user_id)
    if user is None or user.status != "active":
        return None
    return user
