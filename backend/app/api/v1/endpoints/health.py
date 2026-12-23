import httpx
from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError
from app.core.redis import check_redis
from app.core.responses import success
from app.db.session import engine

router = APIRouter()
settings = get_settings()


def check_database() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False


def check_qdrant() -> bool:
    try:
        response = httpx.get(
            f"{settings.qdrant_url.rstrip('/')}/readyz",
            timeout=2.0,
        )
        return response.status_code == 200
    except httpx.HTTPError:
        return False


@router.get("/health", summary="业务健康检查（依赖就绪）")
def health() -> dict:
    checks = {
        "database": check_database(),
        "redis": check_redis(),
        "qdrant": check_qdrant(),
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise ServiceUnavailableError(
            details=[{"field": name, "reason": "unavailable"} for name in failed]
        )
    return success(
        {
            "status": "ok",
            "service": "zhihang-api",
            "version": settings.app_version,
            "checks": checks,
        }
    )
