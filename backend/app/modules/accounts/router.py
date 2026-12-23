from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, CurrentUserDep, DbSession
from app.core.exceptions import ForbiddenError
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.modules.accounts import service
from app.schemas.accounts import (
    AccountCreate,
    AccountPasswordReset,
    AccountRolesUpdate,
    AccountStatusUpdate,
)

router = APIRouter(prefix="/accounts", tags=["accounts"])


def require_account_admin(current_user: CurrentUserDep) -> CurrentUser:
    if not current_user.capabilities.get("account_manage", False):
        raise ForbiddenError("仅全局管理员可以管理账号")
    return current_user


AdminUserDep = Annotated[CurrentUser, Depends(require_account_admin)]


@router.get("", summary="账号列表")
def list_accounts(
    current_user: AdminUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    q: Annotated[str | None, Query(max_length=200)] = None,
    role_code: Annotated[str | None, Query(max_length=32)] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> dict:
    query = service.list_accounts_query(q=q, role_code=role_code, status=status_filter)
    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    users = list(db.execute(query.offset(params.offset).limit(params.limit)).scalars())
    return success(build_page(service.serialize_accounts(db, users, current_user), total, params))


@router.post("", status_code=status.HTTP_201_CREATED, summary="创建账号并分配角色")
def create_account(payload: AccountCreate, current_user: AdminUserDep, db: DbSession) -> dict:
    user = service.create_account(
        db,
        current_user,
        name=payload.name,
        email=payload.email,
        password=payload.password,
        role_codes=payload.role_codes,
    )
    return success(
        service.serialize_account(db, user, current_user),
        message="账号已创建",
    )


@router.get("/{user_id}", summary="账号详情与知识库成员关系")
def get_account(user_id: int, current_user: AdminUserDep, db: DbSession) -> dict:
    user = service.get_account(db, user_id)
    return success(service.serialize_account(db, user, current_user))


@router.put("/{user_id}/roles", summary="整体替换账号全局角色")
def replace_roles(
    user_id: int,
    payload: AccountRolesUpdate,
    current_user: AdminUserDep,
    db: DbSession,
) -> dict:
    user = service.get_account(db, user_id)
    user = service.replace_roles(db, current_user, user, payload.role_codes)
    return success(
        service.serialize_account(db, user, current_user),
        message="全局角色已更新",
    )


@router.patch("/{user_id}/status", summary="启用或禁用账号")
def update_status(
    user_id: int,
    payload: AccountStatusUpdate,
    current_user: AdminUserDep,
    db: DbSession,
) -> dict:
    user = service.get_account(db, user_id)
    user = service.update_status(db, current_user, user, payload.status)
    return success(
        service.serialize_account(db, user, current_user),
        message="账号已启用" if user.status == "active" else "账号已禁用",
    )


@router.post("/{user_id}/reset-password", summary="管理员重置账号密码")
def reset_password(
    user_id: int,
    payload: AccountPasswordReset,
    current_user: AdminUserDep,
    db: DbSession,
) -> dict:
    user = service.get_account(db, user_id)
    service.reset_password(db, current_user, user, payload.new_password)
    return success({"reset": True}, message="密码已重置，该账号需重新登录")
