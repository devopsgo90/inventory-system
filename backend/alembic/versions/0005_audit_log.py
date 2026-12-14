"""Audit log.

Revision ID: 0005_audit
Revises: 0004_stock
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID

revision: str = "0005_audit"
down_revision: str | None = "0004_stock"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity_type", sa.String(50)),
        sa.Column("entity_id", sa.BigInteger()),
        sa.Column("changes", JSONB()),
        sa.Column("ip_address", INET),
        sa.Column("request_id", UUID(as_uuid=True)),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
    )
    op.execute("CREATE INDEX ix_audit_created ON audit_logs (created_at DESC)")
    op.create_index("ix_audit_entity", "audit_logs", ["entity_type", "entity_id"])
    op.execute("CREATE INDEX ix_audit_user ON audit_logs (user_id, created_at DESC)")


def downgrade() -> None:
    op.drop_table("audit_logs")
