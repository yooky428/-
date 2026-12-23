import hashlib
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.config import get_settings
from app.core.context import get_request_id
from app.core.exceptions import AppError, ErrorCode, ForbiddenError
from app.core.logging import get_logger
from app.core.pagination import PageParams
from app.db.base import utcnow
from app.models.audit import AuditLog
from app.models.document import Document, DocumentChunk, DocumentSection, ProcessingJob
from app.models.knowledge import KBMember, KnowledgeBase
from app.models.user import User
from app.modules.documents.pipeline import run_document_job
from app.modules.documents.storage import absolute_path, delete_file, move_file, upload_root
from app.modules.knowledge import service as knowledge_service
from app.rag.indexing import delete_document_points_best_effort

logger = get_logger(__name__)

ALLOWED_TYPES = {"pdf", "docx", "md"}
BUSY_JOB_STATUSES = {"queued", "running"}
STATUS_LABELS = {
    "pending": "等待解析",
    "parsing": "解析中",
    "success": "已就绪",
    "failed": "解析失败",
}
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "md": "text/markdown; charset=utf-8",
}
CHUNK_SIZE = 1024 * 1024


@dataclass
class SavedUpload:
    path: Path
    file_hash: str
    size_bytes: int
    doc_type: str
    original_name: str


def is_global_admin(current_user: CurrentUser) -> bool:
    return current_user.has_role("global_admin")


def is_member(db: Session, knowledge_base_id: int, user_id: int) -> bool:
    return (
        db.execute(
            select(KBMember.id).where(
                KBMember.knowledge_base_id == knowledge_base_id,
                KBMember.user_id == user_id,
            )
        ).scalar_one_or_none()
        is not None
    )


def get_document(db: Session, document_id: int) -> Document:
    document = db.get(Document, document_id)
    if document is None:
        raise AppError(ErrorCode.NOT_FOUND, "文档不存在")
    return document


def _knowledge_base(db: Session, document: Document) -> KnowledgeBase:
    kb = db.get(KnowledgeBase, document.knowledge_base_id)
    if kb is None:
        raise AppError(ErrorCode.NOT_FOUND, "文档所属知识库不存在")
    return kb


def ensure_document_readable(
    db: Session, current_user: CurrentUser, document_id: int
) -> tuple[Document, KnowledgeBase]:
    document = get_document(db, document_id)
    kb = _knowledge_base(db, document)
    if kb.status != "active":
        raise AppError(ErrorCode.KB_RECYCLED)
    if is_global_admin(current_user):
        return document, kb
    if not is_member(db, kb.id, current_user.user.id):
        raise AppError(ErrorCode.NOT_FOUND, "文档不存在")
    return document, kb


def ensure_document_manageable(
    db: Session, current_user: CurrentUser, document_id: int
) -> tuple[Document, KnowledgeBase]:
    document, kb = ensure_document_readable(db, current_user, document_id)
    if not knowledge_service.can_manage(db, current_user, kb):
        raise ForbiddenError("没有该文档的管理权限")
    return document, kb


def ensure_kb_documents_access(
    db: Session, current_user: CurrentUser, knowledge_base_id: int
) -> KnowledgeBase:
    kb = db.get(KnowledgeBase, knowledge_base_id)
    if kb is None:
        raise AppError(ErrorCode.NOT_FOUND, "知识库不存在")
    if kb.status != "active":
        raise AppError(ErrorCode.KB_RECYCLED)
    if is_global_admin(current_user):
        return kb
    if not is_member(db, kb.id, current_user.user.id):
        raise AppError(ErrorCode.NOT_FOUND, "知识库不存在")
    return kb


def visible_document_query(
    db: Session, current_user: CurrentUser, knowledge_base_id: int | None = None
) -> Select[Any]:
    if knowledge_base_id is not None:
        ensure_kb_documents_access(db, current_user, knowledge_base_id)
        return select(Document).where(Document.knowledge_base_id == knowledge_base_id)
    kb_ids = accessible_kb_ids(db, current_user)
    return select(Document).where(Document.knowledge_base_id.in_(kb_ids))


def accessible_kb_ids(db: Session, current_user: CurrentUser) -> list[int]:
    if is_global_admin(current_user):
        query = select(KnowledgeBase.id).where(KnowledgeBase.status == "active")
    else:
        query = (
            select(KnowledgeBase.id)
            .join(KBMember, KBMember.knowledge_base_id == KnowledgeBase.id)
            .where(
                KnowledgeBase.status == "active",
                KBMember.user_id == current_user.user.id,
            )
        )
    return list(db.execute(query).scalars().all())


def latest_jobs(db: Session, document_ids: list[int]) -> dict[int, ProcessingJob]:
    if not document_ids:
        return {}
    rows = db.execute(
        select(ProcessingJob)
        .where(ProcessingJob.document_id.in_(document_ids))
        .order_by(
            ProcessingJob.document_id,
            ProcessingJob.created_at.desc(),
            ProcessingJob.id.desc(),
        )
    ).scalars()
    result: dict[int, ProcessingJob] = {}
    for job in rows:
        result.setdefault(job.document_id, job)
    return result


def serialize_job(job: ProcessingJob | None) -> dict[str, Any] | None:
    if job is None:
        return None
    return {
        "id": job.id,
        "document_id": job.document_id,
        "status": job.status,
        "step": job.step,
        "attempt": job.attempt,
        "error": job.error,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "created_at": job.created_at,
    }


def _load_users(db: Session, user_ids: set[int]) -> dict[int, User]:
    if not user_ids:
        return {}
    rows = db.execute(select(User).where(User.id.in_(user_ids))).scalars().all()
    return {user.id: user for user in rows}


def serialize_documents(
    db: Session, documents: list[Document], *, include_job: bool = False
) -> list[dict[str, Any]]:
    if not documents:
        return []
    ids = [document.id for document in documents]
    users = _load_users(
        db,
        {document.owner_user_id for document in documents}
        | {document.created_by_user_id for document in documents},
    )
    kb_ids = {document.knowledge_base_id for document in documents}
    knowledge_bases = {
        kb.id: kb
        for kb in db.execute(select(KnowledgeBase).where(KnowledgeBase.id.in_(kb_ids)))
        .scalars()
        .all()
    }
    jobs = latest_jobs(db, ids)
    section_counts: dict[int, int] = {}
    if include_job:
        rows = db.execute(
            select(DocumentSection.document_id, func.count(DocumentSection.id))
            .where(DocumentSection.document_id.in_(ids))
            .group_by(DocumentSection.document_id)
        ).all()
        section_counts = {document_id: int(count) for document_id, count in rows}

    result: list[dict[str, Any]] = []
    for document in documents:
        job = jobs.get(document.id)
        owner = users.get(document.owner_user_id)
        creator = users.get(document.created_by_user_id)
        kb = knowledge_bases.get(document.knowledge_base_id)
        updating = bool(
            job
            and job.status in BUSY_JOB_STATUSES
            and document.status not in ("pending", "parsing")
        )
        item: dict[str, Any] = {
            "id": document.id,
            "knowledge_base_id": document.knowledge_base_id,
            "knowledge_base_name": kb.name if kb else "已删除知识库",
            "title": document.title,
            "source": document.source,
            "doc_type": document.doc_type.upper(),
            "version": document.version,
            "size_bytes": document.size_bytes,
            "page_count": document.page_count,
            "owner_user_id": document.owner_user_id,
            "owner_name": owner.name if owner else "已注销用户",
            "owner_avatar_key": owner.avatar_key if owner else None,
            "created_by_user_id": document.created_by_user_id,
            "created_by_name": creator.name if creator else "已注销用户",
            "created_by_avatar_key": creator.avatar_key if creator else None,
            "status": document.status,
            "status_label": STATUS_LABELS.get(document.status, document.status),
            "error_message": document.error_message,
            "indexed_at": document.indexed_at,
            "is_updating": updating,
            "created_at": document.created_at,
            "updated_at": document.updated_at,
        }
        if include_job:
            item["latest_job"] = serialize_job(job)
            item["sections_count"] = section_counts.get(document.id, 0)
        result.append(item)
    return result


def serialize_document(
    db: Session, document: Document, *, include_job: bool = True
) -> dict[str, Any]:
    return serialize_documents(db, [document], include_job=include_job)[0]


def document_list_query(
    db: Session, current_user: CurrentUser, knowledge_base_id: int
) -> Select[Any]:
    ensure_kb_documents_access(db, current_user, knowledge_base_id)
    return select(Document).where(Document.knowledge_base_id == knowledge_base_id)


def paginate_documents(
    db: Session, query: Select[Any], params: PageParams
) -> tuple[list[dict[str, Any]], int]:
    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    documents = list(db.execute(query.offset(params.offset).limit(params.limit)).scalars().all())
    return serialize_documents(db, documents), total


def document_summary(
    db: Session, current_user: CurrentUser, knowledge_base_id: int | None
) -> dict[str, int]:
    if knowledge_base_id is not None:
        ensure_kb_documents_access(db, current_user, knowledge_base_id)
        kb_ids = [knowledge_base_id]
    else:
        kb_ids = accessible_kb_ids(db, current_user)
    if not kb_ids:
        return {"total": 0, "pending": 0, "parsing": 0, "success": 0, "failed": 0}
    rows = db.execute(
        select(Document.status, func.count(Document.id))
        .where(Document.knowledge_base_id.in_(kb_ids))
        .group_by(Document.status)
    ).all()
    counts = {status: int(count) for status, count in rows}
    return {
        "total": sum(counts.values()),
        "pending": counts.get("pending", 0),
        "parsing": counts.get("parsing", 0),
        "success": counts.get("success", 0),
        "failed": counts.get("failed", 0),
    }


def _normalize_filename(filename: str | None) -> str:
    if not filename:
        raise AppError(ErrorCode.VALIDATION_ERROR, "请选择要上传的文件")
    return Path(filename).name


async def save_upload(file: UploadFile) -> SavedUpload:
    original_name = _normalize_filename(file.filename)
    suffix = Path(original_name).suffix.lower().lstrip(".")
    if suffix not in ALLOWED_TYPES:
        raise AppError(
            ErrorCode.UNSUPPORTED_FILE_TYPE,
            "仅支持 PDF、DOCX 和 MD 文件",
            details=[{"field": "file", "reason": "仅支持 .pdf、.docx、.md 文件"}],
        )
    temp_dir = upload_root() / ".tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / f"{uuid4().hex}.{suffix}"
    hasher = hashlib.sha256()
    size = 0
    max_bytes = get_settings().max_upload_bytes
    try:
        with temp_path.open("wb") as output:
            while chunk := await file.read(CHUNK_SIZE):
                size += len(chunk)
                if size > max_bytes:
                    raise AppError(ErrorCode.FILE_TOO_LARGE)
                hasher.update(chunk)
                output.write(chunk)
        if size == 0:
            raise AppError(ErrorCode.VALIDATION_ERROR, "不能上传空文件")
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    return SavedUpload(
        path=temp_path,
        file_hash=hasher.hexdigest(),
        size_bytes=size,
        doc_type=suffix,
        original_name=original_name,
    )


def _check_duplicate(
    db: Session,
    knowledge_base_id: int,
    file_hash: str,
    *,
    exclude_document_id: int | None = None,
) -> None:
    query = select(Document).where(
        Document.knowledge_base_id == knowledge_base_id,
        Document.file_hash == file_hash,
    )
    if exclude_document_id is not None:
        query = query.where(Document.id != exclude_document_id)
    existing = db.execute(query).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            ErrorCode.DUPLICATE_DOCUMENT,
            details=[
                {"field": "file", "reason": f"已存在相同文件：{existing.title}"},
                {"field": "existing_document_id", "reason": str(existing.id)},
                {"field": "existing_document_title", "reason": existing.title},
            ],
        )


def create_document(
    db: Session,
    current_user: CurrentUser,
    kb: KnowledgeBase,
    saved: SavedUpload,
    *,
    title: str,
    source: str,
    version: str,
) -> tuple[Document, ProcessingJob]:
    if not knowledge_service.can_manage(db, current_user, kb):
        raise ForbiddenError("没有该知识库的管理权限")
    try:
        _check_duplicate(db, kb.id, saved.file_hash)
    except Exception:
        saved.path.unlink(missing_ok=True)
        raise
    file_key = f"kb_{kb.id}/{uuid4().hex}.{saved.doc_type}"
    try:
        move_file(saved.path, file_key)
    except Exception:
        saved.path.unlink(missing_ok=True)
        raise
    title = title.strip()[:255] or Path(saved.original_name).stem[:255] or "未命名文档"
    source = source.strip()[:255]
    version = version.strip()[:32] or "v1.0"
    document = Document(
        knowledge_base_id=kb.id,
        title=title,
        source=source,
        doc_type=saved.doc_type,
        version=version,
        file_key=file_key,
        file_hash=saved.file_hash,
        size_bytes=saved.size_bytes,
        page_count=None,
        owner_user_id=current_user.user.id,
        created_by_user_id=current_user.user.id,
        status="pending",
    )
    db.add(document)
    try:
        db.flush()
        job = ProcessingJob(document_id=document.id, status="queued", step="queued")
        db.add(job)
        db.flush()
        db.commit()
    except Exception:
        db.rollback()
        delete_file(file_key)
        raise
    db.refresh(document)
    db.refresh(job)
    return document, job


def dispatch_document_job(
    document_id: int,
    job_id: int,
    *,
    mode: str = "process",
    **kwargs: Any,
) -> None:
    try:
        from app.workers.tasks import process_document

        process_document.delay(
            document_id=document_id,
            job_id=job_id,
            mode=mode,
            **kwargs,
        )
    except Exception:
        # Broker 不可用时在 API 进程内降级处理（MD 可完整解析）。
        logger.exception("document_task_dispatch_failed", document_id=document_id, job_id=job_id)
        thread = threading.Thread(
            target=run_document_job,
            args=(document_id, job_id),
            kwargs={"mode": mode, **kwargs},
            daemon=True,
        )
        thread.start()


def update_document(
    db: Session,
    current_user: CurrentUser,
    document: Document,
    kb: KnowledgeBase,
    *,
    title: str | None,
    source: str | None,
    version: str | None,
    owner_user_id: int | None,
) -> Document:
    if not knowledge_service.can_manage(db, current_user, kb):
        raise ForbiddenError("没有该文档的管理权限")
    before = {
        "title": document.title,
        "source": document.source,
        "version": document.version,
        "owner_user_id": document.owner_user_id,
    }
    if title is not None:
        document.title = title
    if source is not None:
        document.source = source
    if version is not None:
        document.version = version
    if owner_user_id is not None and owner_user_id != document.owner_user_id:
        owner = db.get(User, owner_user_id)
        if owner is None:
            raise AppError(ErrorCode.NOT_FOUND, "负责人不存在")
        if owner.status != "active":
            raise AppError(ErrorCode.VALIDATION_ERROR, "负责人账号已禁用")
        if not (is_global_admin(current_user) or is_member(db, kb.id, owner_user_id)):
            raise AppError(ErrorCode.VALIDATION_ERROR, "负责人必须是该知识库成员")
        document.owner_user_id = owner_user_id
    document.updated_at = utcnow()
    db.add(
        AuditLog(
            actor_user_id=current_user.user.id,
            action="document.update",
            entity_type="document",
            entity_id=document.id,
            before_json=before,
            after_json={
                "title": document.title,
                "source": document.source,
                "version": document.version,
                "owner_user_id": document.owner_user_id,
            },
            request_id=get_request_id(),
        )
    )
    db.commit()
    db.refresh(document)
    return document


def delete_document(
    db: Session, current_user: CurrentUser, document: Document, kb: KnowledgeBase
) -> None:
    if not knowledge_service.can_manage(db, current_user, kb):
        raise ForbiddenError("没有该文档的管理权限")
    running = (
        db.execute(
            select(ProcessingJob).where(
                ProcessingJob.document_id == document.id,
                ProcessingJob.status.in_(BUSY_JOB_STATUSES),
            )
        )
        .scalars()
        .all()
    )
    for job in running:
        job.status = "failed"
        job.error = "文档已删除，任务已取消"
        job.finished_at = utcnow()
    file_key = document.file_key
    document_id = document.id
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    db.execute(delete(DocumentSection).where(DocumentSection.document_id == document.id))
    db.execute(delete(ProcessingJob).where(ProcessingJob.document_id == document.id))
    db.delete(document)
    db.add(
        AuditLog(
            actor_user_id=current_user.user.id,
            action="document.delete",
            entity_type="document",
            entity_id=document_id,
            before_json={
                "title": document.title,
                "knowledge_base_id": kb.id,
                "file_key": document.file_key,
            },
            request_id=get_request_id(),
        )
    )
    db.commit()
    delete_document_points_best_effort(document_id)
    delete_file(file_key)


def _latest_job(db: Session, document_id: int) -> ProcessingJob | None:
    return db.execute(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def ensure_document_idle(db: Session, document: Document) -> None:
    job = _latest_job(db, document.id)
    if job is not None and job.status in BUSY_JOB_STATUSES:
        raise AppError(ErrorCode.DOCUMENT_BUSY)
    if document.status in ("pending", "parsing"):
        raise AppError(ErrorCode.DOCUMENT_BUSY)


def reindex_document(
    db: Session, current_user: CurrentUser, document: Document, kb: KnowledgeBase
) -> tuple[Document, ProcessingJob]:
    if not knowledge_service.can_manage(db, current_user, kb):
        raise ForbiddenError("没有该文档的管理权限")
    if document.status not in ("success", "failed"):
        raise AppError(ErrorCode.DOCUMENT_BUSY)
    ensure_document_idle(db, document)
    job = ProcessingJob(document_id=document.id, status="queued", step="queued")
    db.add(job)
    db.commit()
    db.refresh(job)
    dispatch_document_job(document.id, job.id, mode="reindex")
    db.refresh(document)
    return document, job


def retry_document(
    db: Session, current_user: CurrentUser, document: Document, kb: KnowledgeBase
) -> tuple[Document, ProcessingJob]:
    if not knowledge_service.can_manage(db, current_user, kb):
        raise ForbiddenError("没有该文档的管理权限")
    if document.status != "failed":
        raise AppError(ErrorCode.DOCUMENT_BUSY)
    job = ProcessingJob(document_id=document.id, status="queued", step="queued")
    document.status = "parsing"
    document.error_message = None
    document.updated_at = utcnow()
    db.add(job)
    db.commit()
    db.refresh(job)
    dispatch_document_job(document.id, job.id, mode="process")
    db.refresh(document)
    return document, job


def suggest_version(current: str) -> str:
    match = re.fullmatch(r"[vV]?(\d+)\.(\d+)", current.strip())
    if match:
        return f"v{match.group(1)}.{int(match.group(2)) + 1}"
    match = re.fullmatch(r"[vV]?(\d+)", current.strip())
    if match:
        return f"v{int(match.group(1)) + 1}.0"
    return "v2.0"


def replace_document_file(
    db: Session,
    current_user: CurrentUser,
    document: Document,
    kb: KnowledgeBase,
    saved: SavedUpload,
    *,
    version: str | None,
) -> tuple[Document, ProcessingJob]:
    if not knowledge_service.can_manage(db, current_user, kb):
        delete_file(str(saved.path.relative_to(upload_root())))
        raise ForbiddenError("没有该文档的管理权限")
    ensure_document_idle(db, document)
    if saved.file_hash == document.file_hash:
        delete_file(str(saved.path.relative_to(upload_root())))
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "文件与当前版本相同，未创建更新任务",
            status_code=409,
        )
    try:
        _check_duplicate(
            db,
            kb.id,
            saved.file_hash,
            exclude_document_id=document.id,
        )
    except Exception:
        delete_file(str(saved.path.relative_to(upload_root())))
        raise

    job = ProcessingJob(document_id=document.id, status="queued", step="queued")
    db.add(job)
    db.flush()
    new_file_key = f"kb_{kb.id}/pending_{job.id}_{uuid4().hex}.{saved.doc_type}"
    move_file(saved.path, new_file_key)
    db.commit()
    db.refresh(job)
    dispatch_document_job(
        document.id,
        job.id,
        mode="replace",
        new_file_key=new_file_key,
        new_file_hash=saved.file_hash,
        new_size_bytes=saved.size_bytes,
        new_version=(version or suggest_version(document.version)).strip()[:32],
    )
    db.refresh(document)
    return document, job


def list_sections(
    db: Session, document: Document, params: PageParams
) -> tuple[list[dict[str, Any]], int]:
    if document.status in ("pending", "parsing"):
        raise AppError(ErrorCode.DOCUMENT_BUSY)
    if document.status == "failed":
        raise AppError(ErrorCode.INVALID_REQUEST, "文档解析失败，暂无章节内容", status_code=422)
    query = select(DocumentSection).where(DocumentSection.document_id == document.id)
    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    rows = (
        db.execute(
            query.order_by(DocumentSection.order_index, DocumentSection.id)
            .offset(params.offset)
            .limit(params.limit)
        )
        .scalars()
        .all()
    )
    items = [
        {
            "id": row.id,
            "document_id": row.document_id,
            "title": row.title,
            "page_from": row.page_from,
            "page_to": row.page_to,
            "order_index": row.order_index,
        }
        for row in rows
    ]
    return items, total


def get_section(db: Session, document: Document, section_id: int) -> DocumentSection:
    if document.status in ("pending", "parsing"):
        raise AppError(ErrorCode.DOCUMENT_BUSY)
    if document.status == "failed":
        raise AppError(ErrorCode.INVALID_REQUEST, "文档解析失败，暂无章节内容", status_code=422)
    section = db.get(DocumentSection, section_id)
    if section is None or section.document_id != document.id:
        raise AppError(ErrorCode.NOT_FOUND, "章节不存在")
    return section


def serialize_section(section: DocumentSection, *, include_content: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": section.id,
        "document_id": section.document_id,
        "title": section.title,
        "page_from": section.page_from,
        "page_to": section.page_to,
        "order_index": section.order_index,
    }
    if include_content:
        data["content"] = section.content
    return data


def list_jobs(db: Session, document: Document, params: PageParams) -> tuple[list[dict], int]:
    query = select(ProcessingJob).where(ProcessingJob.document_id == document.id)
    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    jobs = (
        db.execute(
            query.order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        .scalars()
        .all()
    )
    return [serialize_job(job) for job in jobs if job is not None], total


def file_content_type(document: Document) -> str:
    return CONTENT_TYPES.get(document.doc_type.lower(), "application/octet-stream")


def build_query_filters(
    query: Select[Any],
    *,
    status_filter: str | None,
    doc_type: str | None,
    owner_user_id: int | None,
    q: str | None,
    sort: str,
) -> Select[Any]:
    if status_filter:
        query = query.where(Document.status == status_filter)
    if doc_type:
        query = query.where(Document.doc_type == doc_type.lower())
    if owner_user_id:
        query = query.where(Document.owner_user_id == owner_user_id)
    if q:
        query = query.where(Document.title.like(f"%{q.strip()}%"))
    if sort == "created_at_desc":
        return query.order_by(Document.created_at.desc(), Document.id.desc())
    if sort == "title_asc":
        return query.order_by(Document.title, Document.id)
    return query.order_by(Document.updated_at.desc(), Document.id.desc())


def get_download_path(document: Document) -> Path:
    path = absolute_path(document.file_key)
    if not path.is_file():
        raise AppError(ErrorCode.NOT_FOUND, "原始文件不可用，请重新上传")
    return path
