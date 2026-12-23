"""文档搜索服务。

使用 MySQL 的标题/章节/正文关键词检索，并严格按知识库成员关系过滤；
问答链路使用 `app.rag` 的 Qdrant dense + sparse 混合检索，两者保持一致的权限过滤语义。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.exceptions import AppError, ErrorCode, ForbiddenError
from app.core.pagination import PageParams
from app.models.document import Document, DocumentSection
from app.models.knowledge import KnowledgeBase
from app.models.user import User
from app.modules.documents.service import accessible_kb_ids


def parse_knowledge_base_ids(raw: str | None) -> list[int]:
    """解析逗号分隔的知识库 ID；空值表示不限定。"""
    if raw is None or not raw.strip():
        return []
    ids: list[int] = []
    for part in raw.split(","):
        value = part.strip()
        if not value:
            continue
        try:
            kb_id = int(value)
        except ValueError as exc:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "knowledge_base_ids 必须为逗号分隔的正整数",
            ) from exc
        if kb_id <= 0:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "knowledge_base_ids 必须为逗号分隔的正整数",
            )
        if kb_id not in ids:
            ids.append(kb_id)
    return ids


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def make_snippet(content: str | None, keyword: str, radius: int = 80) -> str:
    """截取围绕命中的片段；没有命中时返回正文开头，避免返回完整长文。"""
    text = " ".join((content or "").split())
    if not text:
        return ""
    lower_text = text.lower()
    lower_keyword = keyword.lower()
    index = lower_text.find(lower_keyword)
    if index < 0:
        return text[: radius * 2]
    start = max(0, index - radius)
    end = min(len(text), index + len(keyword) + radius)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return f"{prefix}{text[start:end]}{suffix}"


def search_documents(
    db: Session,
    current_user: CurrentUser,
    keyword: str,
    knowledge_base_ids: list[int] | None,
    params: PageParams,
) -> tuple[list[dict[str, Any]], int]:
    accessible = set(accessible_kb_ids(db, current_user))
    requested = knowledge_base_ids or []
    if requested and any(kb_id not in accessible for kb_id in requested):
        raise ForbiddenError("包含无权访问的知识库")
    target_ids = requested or sorted(accessible)
    if not target_ids:
        return [], 0

    pattern = f"%{_escape_like(keyword)}%"
    query = (
        select(Document, DocumentSection, KnowledgeBase)
        .join(KnowledgeBase, KnowledgeBase.id == Document.knowledge_base_id)
        .outerjoin(DocumentSection, DocumentSection.document_id == Document.id)
        .where(
            Document.knowledge_base_id.in_(target_ids),
            Document.status == "success",
            KnowledgeBase.status == "active",
            or_(
                Document.title.like(pattern, escape="\\"),
                DocumentSection.title.like(pattern, escape="\\"),
                DocumentSection.content.like(pattern, escape="\\"),
            ),
        )
        .order_by(Document.updated_at.desc(), Document.id.desc(), DocumentSection.order_index.asc())
    )
    total = int(db.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    rows = db.execute(query.offset(params.offset).limit(params.limit)).all()
    if not rows:
        return [], total

    owner_ids = {document.owner_user_id for document, _section, _kb in rows}
    owners = {
        user.id: user
        for user in db.execute(select(User).where(User.id.in_(owner_ids))).scalars().all()
    }
    items: list[dict[str, Any]] = []
    for document, section, kb in rows:
        owner = owners.get(document.owner_user_id)
        items.append(
            {
                "document_id": document.id,
                "document_title": document.title,
                "knowledge_base_id": kb.id,
                "knowledge_base_name": kb.name,
                "section_id": section.id if section else None,
                "section_title": section.title if section else "",
                "page": section.page_from if section else None,
                "snippet": make_snippet(section.content if section else document.title, keyword),
                "owner": {
                    "id": document.owner_user_id,
                    "name": owner.name if owner else "已注销用户",
                },
                "updated_at": document.updated_at.isoformat() + "Z",
            }
        )
    return items, total
