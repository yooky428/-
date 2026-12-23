from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.document import Document, DocumentChunk, DocumentSection, ProcessingJob
from app.models.knowledge import KnowledgeBase
from app.modules.documents.parser import (
    DocumentParseError,
    ParsedDocument,
    ParsedSection,
    parse_document,
)
from app.modules.documents.storage import absolute_path, delete_file
from app.rag.chunking import chunk_sections
from app.rag.indexing import (
    RagIndexError,
    build_point_id,
    delete_points_best_effort,
    embed_drafts,
    index_chunks,
)

logger = get_logger(__name__)


def run_document_job(
    document_id: int,
    job_id: int,
    *,
    mode: str = "process",
    new_file_key: str | None = None,
    new_file_hash: str | None = None,
    new_size_bytes: int | None = None,
    new_version: str | None = None,
) -> None:
    """在独立数据库会话中完成解析、切片、向量索引与任务状态落库。

    失败时回滚数据库并清理本次写入的向量；替换/重建索引失败时保留旧版本可用。
    """
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        document = db.get(Document, document_id)
        if job is None or document is None:
            return

        job.status = "running"
        job.step = "parse"
        job.attempt += 1
        job.started_at = utcnow()
        job.error = None
        if mode in ("process", "retry"):
            document.status = "parsing"
            document.error_message = None
        db.commit()

        old_file_key = document.file_key
        file_key = new_file_key if mode == "replace" else document.file_key
        old_point_ids: list[str] = []
        new_point_ids: list[str] = []
        stage = "parse"
        try:
            parsed: ParsedDocument | None = None
            if file_key is not None:
                path = absolute_path(file_key)
                if path.is_file():
                    parsed = parse_document(path, document.doc_type)
            if parsed is None and mode == "reindex":
                # 演示/种子文档没有原始文件时，允许基于已有 MySQL 章节重建切片与向量索引。
                rows = (
                    db.execute(
                        select(DocumentSection)
                        .where(DocumentSection.document_id == document.id)
                        .order_by(DocumentSection.order_index, DocumentSection.id)
                    )
                    .scalars()
                    .all()
                )
                if rows:
                    parsed = ParsedDocument(
                        sections=[
                            ParsedSection(
                                title=row.title,
                                content=row.content,
                                page_from=row.page_from,
                                page_to=row.page_to,
                            )
                            for row in rows
                        ],
                        page_count=document.page_count,
                    )
            if parsed is None:
                raise DocumentParseError("原始文件不存在，请重新上传")

            old_point_ids = list(
                db.execute(
                    select(DocumentChunk.qdrant_point_id).where(
                        DocumentChunk.document_id == document.id
                    )
                )
                .scalars()
                .all()
            )
            settings = get_settings()
            drafts = chunk_sections(
                parsed.sections,
                chunk_size=settings.chunk_size_chars,
                overlap=settings.chunk_overlap_chars,
            )
            target_version = document.version
            if mode == "replace" and new_version:
                target_version = new_version

            stage = "embed"
            job.step = "embed"
            db.commit()
            vectors, provider_name = embed_drafts(drafts)

            stage = "index"
            job.step = "index"
            db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
            db.execute(delete(DocumentSection).where(DocumentSection.document_id == document.id))
            section_rows = [
                DocumentSection(
                    document_id=document.id,
                    title=section.title[:255],
                    page_from=section.page_from,
                    page_to=section.page_to,
                    order_index=index,
                    content=section.content,
                )
                for index, section in enumerate(parsed.sections)
            ]
            db.add_all(section_rows)
            db.flush()
            section_ids = {index: row.id for index, row in enumerate(section_rows)}

            chunk_rows = [
                DocumentChunk(
                    document_id=document.id,
                    section_id=section_ids.get(draft.section_index),
                    chunk_index=draft.chunk_index,
                    content=draft.content,
                    content_hash=draft.content_hash,
                    qdrant_point_id=build_point_id(document.id, target_version, draft),
                    active=True,
                )
                for draft in drafts
            ]
            db.add_all(chunk_rows)
            new_point_ids = index_chunks(
                kb_id=document.knowledge_base_id,
                document_id=document.id,
                version=target_version,
                drafts=drafts,
                section_ids_by_index=section_ids,
                vectors=vectors,
                provider_name=provider_name,
            )

            document.status = "success"
            document.page_count = parsed.page_count
            document.indexed_at = utcnow()
            document.error_message = None
            document.updated_at = utcnow()
            if mode == "replace":
                if not new_file_key or not new_file_hash or new_size_bytes is None:
                    raise DocumentParseError("替换文件信息缺失")
                document.file_key = new_file_key
                document.file_hash = new_file_hash
                document.size_bytes = new_size_bytes
                if new_version:
                    document.version = new_version
            if mode in ("reindex", "replace"):
                knowledge_base = db.get(KnowledgeBase, document.knowledge_base_id)
                if knowledge_base is not None:
                    knowledge_base.version_epoch += 1
                    knowledge_base.updated_at = utcnow()

            job.step = "index"
            job.status = "success"
            job.error = None
            job.finished_at = utcnow()
            db.commit()
        except Exception as exc:
            db.rollback()
            if new_point_ids:
                delete_points_best_effort(new_point_ids)
            if isinstance(exc, (DocumentParseError, RagIndexError)):
                message = str(exc)
            elif stage == "parse":
                message = "文档解析失败，请检查格式后重试"
            else:
                message = "文档索引失败，请稍后重试"
            job = db.get(ProcessingJob, job_id)
            document = db.get(Document, document_id)
            if job is not None:
                job.status = "failed"
                job.step = stage
                job.error = message
                job.finished_at = utcnow()
            if document is not None and mode in ("process", "retry"):
                document.status = "failed"
                document.error_message = message
                document.updated_at = utcnow()
            if mode == "replace" and new_file_key:
                delete_file(new_file_key)
            db.commit()
            logger.exception(
                "document_job_failed",
                document_id=document_id,
                job_id=job_id,
                mode=mode,
                stage=stage,
            )
        else:
            new_point_set = set(new_point_ids)
            stale_point_ids = [
                point_id for point_id in old_point_ids if point_id not in new_point_set
            ]
            if stale_point_ids:
                delete_points_best_effort(stale_point_ids)
            if mode == "replace" and old_file_key and old_file_key != new_file_key:
                delete_file(old_file_key)
            logger.info(
                "document_job_succeeded",
                document_id=document_id,
                job_id=job_id,
                mode=mode,
                chunks=len(new_point_ids),
            )
