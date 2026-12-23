from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import CurrentUserDep, DbSession
from app.core.exceptions import ForbiddenError
from app.core.pagination import PageParams, build_page, page_params
from app.core.responses import success
from app.modules.documents import service
from app.modules.knowledge import service as knowledge_service
from app.schemas.documents import DocumentUpdate

router = APIRouter(tags=["documents"])


@router.get("/knowledge-bases/{kb_id}/documents", summary="知识库文档列表")
def list_documents(
    kb_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    status_filter: Annotated[
        str | None, Query(alias="status", pattern="^(pending|parsing|success|failed)$")
    ] = None,
    doc_type: Annotated[str | None, Query(pattern="^(?i:pdf|docx|md)$")] = None,
    owner_user_id: Annotated[int | None, Query(gt=0)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: Annotated[
        str, Query(pattern="^(updated_at_desc|created_at_desc|title_asc)$")
    ] = "updated_at_desc",
) -> dict:
    query = service.document_list_query(db, current_user, kb_id)
    query = service.build_query_filters(
        query,
        status_filter=status_filter,
        doc_type=doc_type,
        owner_user_id=owner_user_id,
        q=q,
        sort=sort,
    )
    items, total = service.paginate_documents(db, query, params)
    return success(build_page(items, total, params))


@router.post(
    "/knowledge-bases/{kb_id}/documents",
    status_code=status.HTTP_201_CREATED,
    summary="上传文档",
)
async def upload_document(
    kb_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form()] = "",
    source: Annotated[str, Form()] = "",
    version: Annotated[str, Form()] = "v1.0",
) -> dict:
    kb = service.ensure_kb_documents_access(db, current_user, kb_id)
    if not knowledge_service.can_manage(db, current_user, kb):
        raise ForbiddenError("没有该知识库的管理权限")
    saved = await service.save_upload(file)
    document, job = service.create_document(
        db,
        current_user,
        kb,
        saved,
        title=title,
        source=source,
        version=version,
    )
    service.dispatch_document_job(document.id, job.id, mode="process")
    return success(
        service.serialize_document(db, document),
        message="文档已上传，正在解析",
    )


@router.get("/documents", summary="全部可访问文档列表")
def list_all_documents(
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    knowledge_base_id: Annotated[int | None, Query(gt=0)] = None,
    status_filter: Annotated[
        str | None, Query(alias="status", pattern="^(pending|parsing|success|failed)$")
    ] = None,
    doc_type: Annotated[str | None, Query(pattern="^(?i:pdf|docx|md)$")] = None,
    owner_user_id: Annotated[int | None, Query(gt=0)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: Annotated[
        str, Query(pattern="^(updated_at_desc|created_at_desc|title_asc)$")
    ] = "updated_at_desc",
) -> dict:
    query = service.visible_document_query(db, current_user, knowledge_base_id)
    query = service.build_query_filters(
        query,
        status_filter=status_filter,
        doc_type=doc_type,
        owner_user_id=owner_user_id,
        q=q,
        sort=sort,
    )
    items, total = service.paginate_documents(db, query, params)
    return success(build_page(items, total, params))


@router.get("/documents/summary", summary="文档状态汇总")
def document_summary(
    current_user: CurrentUserDep,
    db: DbSession,
    knowledge_base_id: Annotated[int | None, Query(gt=0)] = None,
) -> dict:
    return success(service.document_summary(db, current_user, knowledge_base_id))


@router.get("/documents/{document_id}", summary="文档详情")
def get_document(document_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    document, _kb = service.ensure_document_readable(db, current_user, document_id)
    return success(service.serialize_document(db, document))


@router.patch("/documents/{document_id}", summary="修改文档元数据")
def update_document(
    document_id: int,
    payload: DocumentUpdate,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    document, kb = service.ensure_document_manageable(db, current_user, document_id)
    document = service.update_document(
        db,
        current_user,
        document,
        kb,
        title=payload.title,
        source=payload.source,
        version=payload.version,
        owner_user_id=payload.owner_user_id,
    )
    return success(service.serialize_document(db, document), message="文档信息已更新")


@router.delete("/documents/{document_id}", summary="永久删除文档")
def delete_document(document_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    document, kb = service.ensure_document_manageable(db, current_user, document_id)
    service.delete_document(db, current_user, document, kb)
    return success({"deleted": True, "document_id": document_id}, message="文档已删除")


@router.put(
    "/documents/{document_id}/file",
    status_code=status.HTTP_202_ACCEPTED,
    summary="替换文档文件",
)
async def replace_document_file(
    document_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    file: Annotated[UploadFile, File()],
    version: Annotated[str | None, Form()] = None,
) -> dict:
    document, kb = service.ensure_document_manageable(db, current_user, document_id)
    saved = await service.save_upload(file)
    document, _job = service.replace_document_file(
        db,
        current_user,
        document,
        kb,
        saved,
        version=version,
    )
    return success(
        service.serialize_document(db, document),
        message="新版本已上传，正在重建索引",
    )


@router.post(
    "/documents/{document_id}/reindex",
    status_code=status.HTTP_202_ACCEPTED,
    summary="重新索引文档",
)
def reindex_document(document_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    document, kb = service.ensure_document_manageable(db, current_user, document_id)
    document, _job = service.reindex_document(db, current_user, document, kb)
    return success(service.serialize_document(db, document), message="已开始重新索引")


@router.post(
    "/documents/{document_id}/retry",
    status_code=status.HTTP_202_ACCEPTED,
    summary="重试失败文档",
)
def retry_document(document_id: int, current_user: CurrentUserDep, db: DbSession) -> dict:
    document, kb = service.ensure_document_manageable(db, current_user, document_id)
    document, _job = service.retry_document(db, current_user, document, kb)
    return success(service.serialize_document(db, document), message="已重新提交解析")


@router.get("/documents/{document_id}/sections", summary="文档章节列表")
def list_sections(
    document_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    document, _kb = service.ensure_document_readable(db, current_user, document_id)
    params = PageParams(page=page, page_size=page_size)
    items, total = service.list_sections(db, document, params)
    return success(build_page(items, total, params))


@router.get("/documents/{document_id}/sections/{section_id}", summary="章节详情")
def get_section(
    document_id: int,
    section_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
) -> dict:
    document, _kb = service.ensure_document_readable(db, current_user, document_id)
    section = service.get_section(db, document, section_id)
    return success(service.serialize_section(section, include_content=True))


@router.get("/documents/{document_id}/file", summary="下载文档原文件")
def download_document(
    document_id: int, current_user: CurrentUserDep, db: DbSession
) -> FileResponse:
    document, _kb = service.ensure_document_readable(db, current_user, document_id)
    path = service.get_download_path(document)
    return FileResponse(
        path,
        media_type=service.file_content_type(document),
        filename=f"{document.title}.{document.doc_type.lower()}",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/documents/{document_id}/jobs", summary="文档处理任务记录")
def list_jobs(
    document_id: int,
    current_user: CurrentUserDep,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
) -> dict:
    document, _kb = service.ensure_document_manageable(db, current_user, document_id)
    items, total = service.list_jobs(db, document, params)
    return success(build_page(items, total, params))
