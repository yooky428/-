from typing import Annotated, Literal, cast

from fastapi import APIRouter, Cookie, File, Request, Response, UploadFile
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import BearerCredentials, CurrentUser, CurrentUserDep, DbSession
from app.core.config import get_settings
from app.core.context import get_request_id
from app.core.exceptions import (
    AppError,
    ErrorCode,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.responses import success
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.audit import AuditLog
from app.models.knowledge import KBMember, KnowledgeBase
from app.models.user import User
from app.modules.auth import avatars, service
from app.modules.auth.captcha import issue_captcha, verify_captcha
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdate,
    RememberLoginRequest,
    RememberTokenRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

ROLE_ORDER = {"global_admin": 0, "kb_admin": 1, "agent": 2, "user": 3}
SameSite = Literal["lax", "strict", "none"]


def _role_list(roles: list[str]) -> list[str]:
    return sorted(roles, key=lambda role: ROLE_ORDER.get(role, 99))


def _user_payload(user: User, roles: list[str]) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "avatar_key": user.avatar_key,
        "status": user.status,
        "roles": _role_list(roles),
    }


def _me_payload(current_user: CurrentUser, db: Session) -> dict:
    user = current_user.user
    roles = list(current_user.roles)
    return {
        "user": _user_payload(user, roles),
        "roles": _role_list(roles),
        "capabilities": current_user.capabilities,
        "knowledge_bases": _accessible_knowledge_bases(db, user, roles),
    }


def _login_payload(user: User, roles: list[str], access_token: str, expires_in: int) -> dict:
    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": expires_in,
        "user": _user_payload(user, roles),
    }


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=cast(SameSite, settings.refresh_cookie_samesite),
        path=settings.refresh_cookie_path,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=settings.refresh_cookie_path,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=cast(SameSite, settings.refresh_cookie_samesite),
    )


def _require_captcha(captcha_id: str, captcha_code: str) -> None:
    try:
        captcha_valid = verify_captcha(captcha_id, captcha_code)
    except RedisError as exc:
        raise ServiceUnavailableError(message="验证码服务暂不可用，请稍后再试") from exc
    if not captcha_valid:
        raise AppError(ErrorCode.CAPTCHA_INVALID)


def _sign_in(db: Session, user: User, response: Response, message: str) -> dict:
    """签发 access token 与 refresh 会话，供密码登录和记住登录复用。"""
    roles = service.get_roles(db, user.id)
    access_token, expires_in = create_access_token(user.id, user.token_version)
    try:
        refresh_token = service.create_refresh_session(user.id)
    except RedisError as exc:
        raise ServiceUnavailableError(message="会话服务暂不可用，请稍后再试") from exc

    _set_refresh_cookie(response, refresh_token)
    return success(_login_payload(user, roles, access_token, expires_in), message=message)


def _accessible_knowledge_bases(db: Session, user: User, roles: list[str]) -> list[dict]:
    if "global_admin" in roles:
        knowledge_bases = (
            db.execute(
                select(KnowledgeBase)
                .where(KnowledgeBase.status == "active")
                .order_by(KnowledgeBase.name)
            )
            .scalars()
            .all()
        )
        return [
            {"id": kb.id, "name": kb.name, "is_admin": True, "can_manage": True}
            for kb in knowledge_bases
        ]

    rows = db.execute(
        select(KnowledgeBase, KBMember.is_admin)
        .join(KBMember, KBMember.knowledge_base_id == KnowledgeBase.id)
        .where(KBMember.user_id == user.id, KnowledgeBase.status == "active")
        .order_by(KnowledgeBase.name)
    ).all()
    return [
        {
            "id": kb.id,
            "name": kb.name,
            "is_admin": is_admin,
            "can_manage": bool(is_admin),
        }
        for kb, is_admin in rows
    ]


@router.get("/captcha", summary="获取图形验证码")
def captcha() -> dict:
    try:
        data = issue_captcha()
    except RedisError as exc:
        raise ServiceUnavailableError(message="验证码服务暂不可用，请稍后再试") from exc
    return success(data)


@router.post("/login", summary="邮箱或手机号密码登录（含验证码）")
def login(payload: LoginRequest, request: Request, response: Response, db: DbSession) -> dict:
    service.enforce_login_rate_limit(request, payload.account)
    _require_captcha(payload.captcha_id, payload.captcha_code)

    user = service.find_user_by_account(db, payload.account)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppError(ErrorCode.INVALID_CREDENTIALS)
    if user.status != "active":
        raise AppError(ErrorCode.ACCOUNT_DISABLED)

    result = _sign_in(db, user, response, "登录成功")
    remember_token, remember_expires_in = service.issue_remember_token(db, user)
    result["data"]["remember_token"] = remember_token
    result["data"]["remember_expires_in"] = remember_expires_in
    return result


@router.post("/switch", summary="使用记住登录令牌快速切换账号（含验证码）")
def switch_account(
    payload: RememberLoginRequest, request: Request, response: Response, db: DbSession
) -> dict:
    # 用令牌摘要作为限流键，避免把明文令牌写入 Redis，也避免不同账号共享额度。
    service.enforce_login_rate_limit(request, hash_refresh_token(payload.remember_token))
    _require_captcha(payload.captcha_id, payload.captcha_code)

    user = service.resolve_remember_token(db, payload.remember_token)
    if user is None:
        raise AppError(ErrorCode.REMEMBER_TOKEN_INVALID)
    return _sign_in(db, user, response, "登录成功")


@router.post("/forget", summary="撤销记住登录令牌")
def forget(payload: RememberTokenRequest, request: Request, db: DbSession) -> dict:
    service.check_request_origin(request)
    service.revoke_remember_token(db, payload.remember_token)
    return success({"forgotten": True}, message="已移除记住登录")


@router.post("/refresh", summary="使用 refresh Cookie 换取新 access token")
def refresh(
    request: Request,
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie(alias=settings.refresh_cookie_name)] = None,
) -> dict:
    service.check_request_origin(request)
    if not refresh_token:
        raise UnauthorizedError()

    try:
        rotated = service.rotate_refresh_session(refresh_token)
    except RedisError as exc:
        raise ServiceUnavailableError(message="会话服务暂不可用，请稍后再试") from exc
    if rotated is None:
        _clear_refresh_cookie(response)
        raise UnauthorizedError()

    user_id, new_refresh_token = rotated
    user = db.get(User, user_id)
    if user is None:
        _clear_refresh_cookie(response)
        raise UnauthorizedError()
    if user.status != "active":
        _clear_refresh_cookie(response)
        raise AppError(ErrorCode.ACCOUNT_DISABLED)

    roles = service.get_roles(db, user.id)
    access_token, expires_in = create_access_token(user.id, user.token_version)
    _set_refresh_cookie(response, new_refresh_token)
    return success(
        _login_payload(user, roles, access_token, expires_in),
        message="会话已刷新",
    )


@router.post("/logout", summary="退出登录")
def logout(
    request: Request,
    response: Response,
    credentials: BearerCredentials,
    refresh_token: Annotated[str | None, Cookie(alias=settings.refresh_cookie_name)] = None,
) -> dict:
    service.check_request_origin(request)
    service.revoke_refresh_session(refresh_token)
    if credentials is not None:
        service.revoke_access_token(credentials.credentials)
    _clear_refresh_cookie(response)
    return success({"logged_out": True}, message="已退出登录")


@router.post("/change-password", summary="当前用户修改密码")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    """校验当前密码后更新摘要并递增 token_version，所有旧会话立即失效。"""
    user = current_user.user
    if not verify_password(payload.current_password, user.password_hash):
        raise AppError(ErrorCode.INVALID_CREDENTIALS, "当前密码不正确")

    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    db.add(
        AuditLog(
            actor_user_id=user.id,
            action="account.password.change",
            entity_type="user",
            entity_id=user.id,
            before_json={"token_version": user.token_version - 1},
            after_json={"token_version": user.token_version},
            request_id=get_request_id(),
        )
    )
    db.commit()
    service.revoke_user_sessions(user.id)
    _clear_refresh_cookie(response)
    return success({"changed": True}, message="密码已修改，请重新登录")


@router.get("/me", summary="当前用户、角色、能力与可访问知识库")
def me(current_user: CurrentUserDep, db: DbSession) -> dict:
    return success(_me_payload(current_user, db))


@router.patch("/me", summary="更新当前用户的昵称与头像")
def update_me(payload: ProfileUpdate, current_user: CurrentUserDep, db: DbSession) -> dict:
    user = current_user.user
    old_avatar_key = user.avatar_key
    before = {"name": user.name, "avatar_key": old_avatar_key}
    user.name = payload.name

    # 前端保存自定义头像资料时省略 avatar_key，避免把刚上传的图片清掉。
    avatar_changed = "avatar_key" in payload.model_fields_set
    if avatar_changed:
        user.avatar_key = payload.avatar_key

    db.add(
        AuditLog(
            actor_user_id=user.id,
            action="account.profile.update",
            entity_type="user",
            entity_id=user.id,
            before_json=before,
            after_json={"name": user.name, "avatar_key": user.avatar_key},
            request_id=get_request_id(),
        )
    )
    db.commit()
    db.refresh(user)

    if avatar_changed and old_avatar_key != user.avatar_key:
        avatars.delete_custom_avatar(old_avatar_key)
    return success(_me_payload(current_user, db), message="个人资料已更新")


@router.post("/me/avatar", summary="上传当前用户的自定义头像")
async def upload_avatar(
    current_user: CurrentUserDep,
    db: DbSession,
    file: Annotated[UploadFile, File()],
) -> dict:
    user = current_user.user
    raw = await avatars.read_upload(file)
    image = await run_in_threadpool(avatars.process_avatar, raw)
    new_avatar_key = await run_in_threadpool(avatars.store_avatar_image, image)

    old_avatar_key = user.avatar_key
    before = {"avatar_key": old_avatar_key}
    user.avatar_key = new_avatar_key
    db.add(
        AuditLog(
            actor_user_id=user.id,
            action="account.avatar.upload",
            entity_type="user",
            entity_id=user.id,
            before_json=before,
            after_json={"avatar_key": new_avatar_key},
            request_id=get_request_id(),
        )
    )
    try:
        db.commit()
    except Exception:
        avatars.delete_custom_avatar(new_avatar_key)
        raise

    db.refresh(user)
    if old_avatar_key != new_avatar_key:
        avatars.delete_custom_avatar(old_avatar_key)
    return success(_me_payload(current_user, db), message="头像已更新")
