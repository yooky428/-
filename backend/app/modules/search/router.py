from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import CurrentUserDep, DbSession
from app.core.exceptions import AppError, ErrorCode
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.modules.search import service

router = APIRouter(prefix="/search", tags=["search"])


@router.get("/documents", summary="按权限搜索成功文档的章节与片段")
def search_documents(
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    q: Annotated[str, Query(min_length=1, max_length=200)],
    knowledge_base_ids: Annotated[str | None, Query(max_length=2000)] = None,
) -> dict:
    keyword = q.strip()
    if not keyword:
        raise AppError(ErrorCode.VALIDATION_ERROR, "搜索关键词不能为空")
    ids = service.parse_knowledge_base_ids(knowledge_base_ids)
    items, total = service.search_documents(db, current_user, keyword, ids, params)
    return success(build_page(items, total, params))
