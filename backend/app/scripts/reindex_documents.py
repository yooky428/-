"""重建全部成功文档的切片、向量与 Qdrant 索引。

用法：
    docker compose exec api python -m app.scripts.reindex_documents
"""

from __future__ import annotations

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.document import Document, ProcessingJob
from app.modules.documents.pipeline import run_document_job


def main() -> None:
    with SessionLocal() as db:
        documents = (
            db.execute(select(Document).where(Document.status == "success").order_by(Document.id))
            .scalars()
            .all()
        )
        jobs: list[tuple[int, int, str]] = []
        for document in documents:
            job = ProcessingJob(document_id=document.id, status="queued", step="queued")
            db.add(job)
            db.flush()
            jobs.append((document.id, job.id, document.title))
        db.commit()

    if not jobs:
        print("没有状态为 success 的文档需要重建索引")
        return

    failed = 0
    for document_id, job_id, title in jobs:
        run_document_job(document_id, job_id, mode="reindex")
        with SessionLocal() as db:
            job = db.get(ProcessingJob, job_id)
            status = job.status if job is not None else "unknown"
            error = job.error if job is not None else None
        print(f"[{status}] document={document_id} {title}" + (f"：{error}" if error else ""))
        if status != "success":
            failed += 1
    print(f"重建完成：成功 {len(jobs) - failed}，失败 {failed}")


if __name__ == "__main__":
    main()
