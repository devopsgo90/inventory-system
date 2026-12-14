"""Master data: categories, warehouses, items.

Revision ID: 0003_master
Revises: 0002_acl
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import CITEXT

revision: str = "0003_master"
down_revision: str | None = "0002_acl"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("code", CITEXT, nullable=False),
        sa.Column("name", CITEXT, nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("code", name="uq_categories_code"),
        sa.UniqueConstraint("name", name="uq_categories_name"),
    )

    op.create_table(
        "warehouses",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("code", CITEXT, nullable=False),
        sa.Column("name", CITEXT, nullable=False),
        sa.Column("address", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("code", name="uq_warehouses_code"),
        sa.UniqueConstraint("name", name="uq_warehouses_name"),
    )

    op.create_table(
        "items",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("sku", CITEXT, nullable=False),
        sa.Column("barcode", sa.String(64)),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("category_id", sa.BigInteger(),
                  sa.ForeignKey("categories.id", ondelete="RESTRICT", name="fk_items_category_id"),
                  nullable=False),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("min_stock", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.BigInteger(),
                  sa.ForeignKey("users.id", ondelete="SET NULL", name="fk_items_created_by")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("sku", name="uq_items_sku"),
        sa.UniqueConstraint("barcode", name="uq_items_barcode"),
        sa.CheckConstraint("min_stock >= 0", name="min_stock_non_negative"),
    )
    op.create_index("ix_items_category_id", "items", ["category_id"])
    op.execute(
        "CREATE INDEX ix_items_name_trgm ON items USING gin (name gin_trgm_ops)"
    )


def downgrade() -> None:
    op.drop_table("items")
    op.drop_table("warehouses")
    op.drop_table("categories")
