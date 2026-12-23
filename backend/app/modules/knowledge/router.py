from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select

from app.api.deps import CurrentUserDep, DbSession
from app.core.exceptions import AppError, ErrorCode
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.models.knowledge import KnowledgeBase
from app.modules.knowledge import service
from app.schemas.knowledge import (
    KnowledgeBaseCreate,
    KnowledgeBaseMemberCreate,
    KnowledgeBaseMemberUpdate,
    KnowledgeBaseRecycle,
    KnowledgeBaseUpdate,
)

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])


@router.get("", summary="知识库列表")
def list_knowledge_bases(
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    scope: Annotated[str, Query(pattern="^(managed|accessible)$")] = "managed",
    status_filter: Annotated[str, Query(alias="status", pattern="^(active|recycled)$")] = "active",
    q: Annotated[str | None, Query(max_length=200)] = None,
    deleted_by_me: Annotated[bool, Query()] = False,
) -> dict:
    if scope == "accessible" and status_filter != "active":
        raise AppError(ErrorCode.VALIDATION_ERROR, "可访问范围不能查询回收站")
    query = service.list_scope_query(db, current_user, scope, status_filter)
    if deleted_by_me:
        if status_filter != "recycled":
            raise AppError(ErrorCode.VALIDATION_ERROR, "仅回收站支持按删除人筛选")
        query = query.where(KnowledgeBase.deleted_by_user_id == current_user.user.id)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(KnowledgeBase.name.like(pattern), KnowledgeBase.description.like(pattern))
        )
    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    knowledge_bases = list(
        db.execute(
            query.order_by(KnowledgeBase.updated_at.desc(), KnowledgeBase.id.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        .scalars()
        .all()
    )
    items = service.serialize_knowledge_bases(db, knowledge_bases, current_user)
    return success(build_page(items, total, params))


@router.post("", status_code=status.HTTP_201_CREATED, summary="创建知识库")
def create_knowledge_base(
    payload: KnowledgeBaseCreate, current_user: CurrentUserDep, db: DbSession
) -> dict:
    kb = service.create_knowledge_base(
        db,
        current_user,
        name=payload.name,
        description=payload.description,
        color=payload.color,
    )
    return success(
        service.serialize_knowledge_base(db, kb, current_user),
        message="知识库已创建",
    )


@router.get("/{kb_id}", summary="知识库详情")
def get_knowledge_base(kb_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    kb = service.ensure_visible(db, current_user, kb_id)
    return success(service.serialize_knowledge_base(db, kb, current_user))


@router.patch("/{kb_id}", summary="修改知识库")
def update_knowledge_base(
    kb_id: int,
    payload: KnowledgeBaseUpdate,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    kb = service.ensure_active_kb(db, kb_id)
    kb = service.update_knowledge_base(
        db,
        current_user,
        kb,
        name=payload.name,
        description=payload.description,
        color=payload.color,
    )
    return success(
        service.serialize_knowledge_base(db, kb, current_user),
        message="知识库已更新",
    )


@router.post("/{kb_id}/recycle", summary="删除知识库到回收站")
def recycle_knowledge_base(
    kb_id: int,
    payload: KnowledgeBaseRecycle,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    kb = service.ensure_active_kb(db, kb_id)
    kb = service.recycle_knowledge_base(
        db,
        current_user,
        kb,
        confirm_name=payload.confirm_name,
        reason=payload.reason,
    )
    return success(
        service.serialize_knowledge_base(db, kb, current_user),
        message="知识库已移入回收站",
    )


@router.post("/{kb_id}/restore", summary="从回收站恢复知识库")
def restore_knowledge_base(kb_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    kb = service.get_knowledge_base(db, kb_id)
    kb = service.restore_knowledge_base(db, current_user, kb)
    return success(
        service.serialize_knowledge_base(db, kb, current_user),
        message="知识库已恢复",
    )


@router.get("/{kb_id}/members", summary="知识库成员列表")
def list_members(
    kb_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> dict:
    kb = service.ensure_manageable_active(db, current_user, kb_id)
    members = service.list_members(db, kb, q=q or "")
    total = len(members)
    items = members[params.offset : params.offset + params.limit]
    return success(build_page(items, total, params))


@router.post(
    "/{kb_id}/members",
    status_code=status.HTTP_201_CREATED,
    summary="添加知识库成员",
)
def add_member(
    kb_id: int,
    payload: KnowledgeBaseMemberCreate,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    kb = service.ensure_manageable_active(db, current_user, kb_id)
    member = service.add_member(
        db,
        current_user,
        kb,
        user_id=payload.user_id,
        is_admin=payload.is_admin,
    )
    return success(
        service.serialized_members(db, [member])[0],
        message="成员已添加",
    )


@router.patch("/{kb_id}/members/{user_id}", summary="调整成员管理员标记")
def update_member(
    kb_id: int,
    user_id: int,
    payload: KnowledgeBaseMemberUpdate,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    kb = service.ensure_manageable_active(db, current_user, kb_id)
    member = service.get_member(db, kb.id, user_id)
    member = service.update_member(
        db,
        current_user,
        kb,
        member,
        is_admin=payload.is_admin,
    )
    return success(
        service.serialized_members(db, [member])[0],
        message="成员权限已更新",
    )


@router.delete("/{kb_id}/members/{user_id}", summary="移除知识库成员")
def remove_member(
    kb_id: int,
    user_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    kb = service.ensure_manageable_active(db, current_user, kb_id)
    member = service.get_member(db, kb.id, user_id)
    service.remove_member(db, current_user, kb, member)
    return success({"deleted": True, "user_id": user_id}, message="成员已移除")


@router.get("/{kb_id}/member-candidates", summary="知识库成员候选账号")
def list_member_candidates(
    kb_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> dict:
    kb = service.ensure_manageable_active(db, current_user, kb_id)
    candidates = service.list_member_candidates(db, kb, q=q or "")
    total = len(candidates)
    items = candidates[params.offset : params.offset + params.limit]
    return success(build_page(items, total, params))
