"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-01
"""
from alembic import op

from app.db.base import Base
import app.models  # noqa: F401  # 注册全部模型

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 首次建表使用模型元数据生成；后续 schema 变更应使用 autogenerate 的增量迁移。
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
