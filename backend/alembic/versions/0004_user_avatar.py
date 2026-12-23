"""users 增加头像预设

Revision ID: 0004_user_avatar
Revises: 0003_remember_tokens
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_user_avatar"
down_revision = "0003_remember_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_key", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar_key")
