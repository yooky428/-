from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utcnow


class QAThread(Base, TimestampMixin):
    __tablename__ = "qa_threads"
    __table_args__ = (Index("ix_qa_threads_user_updated", "user_id", "updated_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(80), default="新会话", nullable=False)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class QAMessage(Base):
    __tablename__ = "qa_messages"
    __table_args__ = (
        Index("ix_qa_messages_thread_created", "thread_id", "created_at"),
        Index("ix_qa_messages_request", "request_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    thread_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    message_role: Mapped[str] = mapped_column(String(16), nullable=False)
    message_type: Mapped[str] = mapped_column(String(24), default="text", nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    payload_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class QARun(Base):
    __tablename__ = "qa_runs"
    __table_args__ = (
        UniqueConstraint("request_id", name="uq_qa_runs_request_id"),
        Index("ix_qa_runs_user_created", "user_id", "created_at"),
        Index("ix_qa_runs_thread_created", "thread_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    thread_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    clarification: Mapped[str] = mapped_column(Text, default="", nullable=False)
    context_question: Mapped[str] = mapped_column(Text, default="", nullable=False)
    classification: Mapped[str | None] = mapped_column(String(40), nullable=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    answer_payload_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    workflow_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    token_usage_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class CitationSnapshot(Base):
    __tablename__ = "citation_snapshots"
    __table_args__ = (
        Index("ix_citation_run", "qa_run_id"),
        Index("ix_citation_ticket", "ticket_id"),
        Index("ix_citation_document", "document_id"),
        Index("ix_citation_kb", "knowledge_base_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    qa_run_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    ticket_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    document_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    doc_title: Mapped[str] = mapped_column(String(255), nullable=False)
    knowledge_base_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    knowledge_base_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    section_title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snippet: Mapped[str] = mapped_column(Text, nullable=False)
    doc_version: Mapped[str] = mapped_column(String(32), nullable=False)
    owner_name: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    doc_status_at_capture: Mapped[str] = mapped_column(
        String(20), default="success", nullable=False
    )
    doc_updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class QAClarification(Base):
    __tablename__ = "qa_clarifications"
    __table_args__ = (
        UniqueConstraint("request_id", name="uq_qa_clarifications_request"),
        Index("ix_qa_clarifications_user_status", "user_id", "status"),
        Index("ix_qa_clarifications_thread", "thread_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    thread_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    clarify_question: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
