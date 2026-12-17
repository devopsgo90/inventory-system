"""Item photos (post-v1): one optional image per item.

Revision ID: 0007_item_photos
Revises: 0006_db_roles

Stored as bytea inside the database so the existing pg_dump backup and
restore procedure (NFR-06) covers photos without extra machinery. The
application role's DML grants come from the default privileges set by
0006; they are re-applied explicitly here for older clusters that were
created before that statement ran.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from psycopg import sql as psql

revision: str = "0007_item_photos"
down_revision: str | None = "0006_db_roles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _app_role() -> str | None:
    role = os.environ.get("APP_DB_USER", "inventory_app")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        return None
    return role


def upgrade() -> None:
    op.create_table(
        "item_photos",
        sa.Column("item_id", sa.BigInteger(),
                  sa.ForeignKey("items.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
    )
    role = _app_role()
    if role:
        exists = op.get_bind().execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}
        ).scalar()
        if exists:
            op.get_bind().connection.execute(psql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {} TO {}"
            ).format(psql.Identifier("item_photos"), psql.Identifier(role)))


def downgrade() -> None:
    op.drop_table("item_photos")
