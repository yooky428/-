"""记住登录令牌

Revision ID: 0003_remember_tokens
Revises: 0002_user_phone
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_remember_tokens"
down_revision = "0002_user_phone"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "remember_tokens",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_token_version", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_remember_tokens_hash"),
    )
    op.create_index("ix_remember_tokens_user", "remember_tokens", ["user_id"])
    op.create_index("ix_remember_tokens_expires", "remember_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_remember_tokens_expires", table_name="remember_tokens")
    op.drop_index("ix_remember_tokens_user", table_name="remember_tokens")
    op.drop_table("remember_tokens")
