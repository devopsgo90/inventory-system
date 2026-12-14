"""Stock engine: enums, stock_levels, transactions, lines, counters.

Revision ID: 0004_stock
Revises: 0003_master
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0004_stock"
down_revision: str | None = "0003_master"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

transaction_type = PgEnum("IN", "OUT", name="transaction_type", create_type=False)
transaction_status = PgEnum("posted", "voided", name="transaction_status", create_type=False)


def upgrade() -> None:
    transaction_type.create(op.get_bind(), checkfirst=True)
    transaction_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "stock_levels",
        sa.Column("item_id", sa.BigInteger(),
                  sa.ForeignKey("items.id", ondelete="RESTRICT", name="fk_stock_levels_item_id"),
                  primary_key=True),
        sa.Column("warehouse_id", sa.BigInteger(),
                  sa.ForeignKey("warehouses.id", ondelete="RESTRICT",
                                name="fk_stock_levels_warehouse_id"),
                  primary_key=True),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity >= 0", name="quantity_non_negative"),
    )
    op.create_index("ix_stock_levels_warehouse", "stock_levels", ["warehouse_id"])

    op.create_table(
        "stock_transactions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("transaction_no", sa.String(32), nullable=False),
        sa.Column("type", transaction_type, nullable=False),
        sa.Column("status", transaction_status, nullable=False,
                  server_default=sa.text("'posted'::transaction_status")),
        sa.Column("warehouse_id", sa.BigInteger(),
                  sa.ForeignKey("warehouses.id", ondelete="RESTRICT",
                                name="fk_stock_transactions_warehouse_id"),
                  nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("reference_no", sa.String(64)),
        sa.Column("counterparty", sa.String(150)),
        sa.Column("notes", sa.Text()),
        sa.Column("idempotency_key", UUID(as_uuid=True)),
        sa.Column("created_by", sa.BigInteger(),
                  sa.ForeignKey("users.id", ondelete="RESTRICT",
                                name="fk_stock_transactions_created_by"),
                  nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("voided_by", sa.BigInteger(),
                  sa.ForeignKey("users.id", ondelete="SET NULL",
                                name="fk_stock_transactions_voided_by")),
        sa.Column("voided_at", sa.DateTime(timezone=True)),
        sa.Column("void_reason", sa.Text()),
        sa.UniqueConstraint("transaction_no", name="uq_stock_transactions_transaction_no"),
        sa.UniqueConstraint("created_by", "idempotency_key", name="uq_trx_idempotency"),
        sa.CheckConstraint(
            "(status = 'posted' AND voided_by IS NULL AND voided_at IS NULL)"
            " OR (status = 'voided' AND voided_by IS NOT NULL"
            " AND voided_at IS NOT NULL AND void_reason IS NOT NULL)",
            name="trx_void",
        ),
    )
    op.execute(
        "CREATE INDEX ix_trx_date ON stock_transactions (transaction_date DESC, id DESC)"
    )
    op.create_index("ix_trx_warehouse", "stock_transactions",
                    ["warehouse_id", "transaction_date"])
    op.create_index("ix_trx_type_date", "stock_transactions",
                    ["type", "transaction_date"])
    op.create_index("ix_trx_created_by", "stock_transactions", ["created_by"])

    op.create_table(
        "stock_transaction_lines",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("transaction_id", sa.BigInteger(),
                  sa.ForeignKey("stock_transactions.id", ondelete="CASCADE",
                                name="fk_stock_transaction_lines_transaction_id"),
                  nullable=False),
        sa.Column("line_no", sa.SmallInteger(), nullable=False),
        sa.Column("item_id", sa.BigInteger(),
                  sa.ForeignKey("items.id", ondelete="RESTRICT",
                                name="fk_stock_transaction_lines_item_id"),
                  nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("balance_after", sa.Numeric(14, 3), nullable=False),
        sa.Column("notes", sa.String(255)),
        sa.UniqueConstraint("transaction_id", "line_no", name="uq_trx_lines_txn_line"),
        sa.UniqueConstraint("transaction_id", "item_id", name="uq_trx_lines_txn_item"),
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
        sa.CheckConstraint("balance_after >= 0",
                           name="balance_non_negative"),
    )
    op.create_index("ix_trx_lines_item", "stock_transaction_lines",
                    ["item_id", "transaction_id"])

    op.create_table(
        "transaction_counters",
        sa.Column("type", transaction_type, primary_key=True),
        sa.Column("counter_date", sa.Date(), primary_key=True),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("transaction_counters")
    op.drop_table("stock_transaction_lines")
    op.drop_table("stock_transactions")
    op.drop_table("stock_levels")
    transaction_status.drop(op.get_bind(), checkfirst=True)
    transaction_type.drop(op.get_bind(), checkfirst=True)
