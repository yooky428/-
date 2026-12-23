from sqlalchemy import BigInteger, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Feedback(Base, TimestampMixin):
    __tablename__ = "feedbacks"
    __table_args__ = (
        UniqueConstraint("user_id", "qa_run_id", name="uq_feedbacks_user_run"),
        Index("ix_feedbacks_created", "created_at"),
        Index("ix_feedbacks_rating", "rating"),
        Index("ix_feedbacks_qa_run", "qa_run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    qa_run_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    rating: Mapped[str] = mapped_column(String(8), nullable=False)
    reason: Mapped[str] = mapped_column(String(120), default="", nullable=False)
