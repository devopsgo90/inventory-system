"""Stock engine models: balances, transactions, lines, number counters."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    desc,
    func,
)
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

TRANSACTION_TYPE = PgEnum("IN", "OUT", name="transaction_type")
TRANSACTION_STATUS = PgEnum("posted", "voided", name="transaction_status")


class TransactionType(str, enum.Enum):  # noqa: UP042  # str() stays name-based; Pydantic/PgEnum rely on (str, Enum)
    IN = "IN"
    OUT = "OUT"


class TransactionStatus(str, enum.Enum):  # noqa: UP042  # same rationale as TransactionType
    posted = "posted"
    voided = "voided"


class StockLevel(Base):
    """Current balance per (item, warehouse). Written only by StockService."""

    __tablename__ = "stock_levels"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="quantity_non_negative"),
        Index("ix_stock_levels_warehouse", "warehouse_id"),
    )

    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="RESTRICT"), primary_key=True
    )
    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey("warehouses.id", ondelete="RESTRICT"), primary_key=True
    )
    quantity: Mapped[float] = mapped_column(Numeric(14, 3), default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class StockTransaction(Base):
    __tablename__ = "stock_transactions"
    __table_args__ = (
        UniqueConstraint("created_by", "idempotency_key", name="uq_trx_idempotency"),
        CheckConstraint(
            "(status = 'posted' AND voided_by IS NULL AND voided_at IS NULL)"
            " OR (status = 'voided' AND voided_by IS NOT NULL"
            " AND voided_at IS NOT NULL AND void_reason IS NOT NULL)",
            name="trx_void",
        ),
        Index("ix_trx_date", desc("transaction_date"), "id"),
        Index("ix_trx_warehouse", "warehouse_id", "transaction_date"),
        Index("ix_trx_type_date", "type", "transaction_date"),
        Index("ix_trx_created_by", "created_by"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    transaction_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    type: Mapped[TransactionType] = mapped_column(TRANSACTION_TYPE, nullable=False)
    status: Mapped[TransactionStatus] = mapped_column(
        TRANSACTION_STATUS, default=TransactionStatus.posted, nullable=False
    )
    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    reference_no: Mapped[str | None] = mapped_column(String(64))
    counterparty: Mapped[str | None] = mapped_column(String(150))
    notes: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    voided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(Text)


class StockTransactionLine(Base):
    __tablename__ = "stock_transaction_lines"
    __table_args__ = (
        UniqueConstraint("transaction_id", "line_no", name="uq_trx_lines_txn_line"),
        UniqueConstraint("transaction_id", "item_id", name="uq_trx_lines_txn_item"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("balance_after >= 0", name="balance_non_negative"),
        Index("ix_trx_lines_item", "item_id", "transaction_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("stock_transactions.id", ondelete="CASCADE"), nullable=False
    )
    line_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    balance_after: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255))


class TransactionCounter(Base):
    """Per-day, per-type counter behind readable transaction numbers."""

    __tablename__ = "transaction_counters"

    type: Mapped[TransactionType] = mapped_column(TRANSACTION_TYPE, primary_key=True)
    counter_date: Mapped[date] = mapped_column(Date, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
