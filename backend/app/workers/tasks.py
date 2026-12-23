from app.modules.documents.pipeline import run_document_job
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.ping")
def ping() -> dict[str, str]:
    return {"status": "ok"}


@celery_app.task(name="app.workers.tasks.process_document")
def process_document(
    document_id: int,
    job_id: int,
    mode: str = "process",
    new_file_key: str | None = None,
    new_file_hash: str | None = None,
    new_size_bytes: int | None = None,
    new_version: str | None = None,
) -> dict[str, int]:
    run_document_job(
        document_id,
        job_id,
        mode=mode,
        new_file_key=new_file_key,
        new_file_hash=new_file_hash,
        new_size_bytes=new_size_bytes,
        new_version=new_version,
    )
    return {"document_id": document_id, "job_id": job_id}
