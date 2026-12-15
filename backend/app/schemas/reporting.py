"""Output models for the dashboard and audit endpoints (Phase 5)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from app.schemas.transactions import _Ser

# --- dashboard (FR-DASH) ---


class DashboardSummary(_Ser):
    """FR-DASH-01 summary cards."""

    active_items: int
    warehouses: int
    low_stock_items: int
    out_of_stock_items: int
    transactions_today_in: int
    transactions_today_out: int


class MovementDay(_Ser):
    """One point of the 30-day in/out chart (FR-DASH-02)."""

    date: date
    quantity_in: Decimal
    quantity_out: Decimal
    transactions_in: int
    transactions_out: int


class MovementsOut(_Ser):
    days: int
    date_from: date
    date_to: date
    points: list[MovementDay]


class RecentTransaction(_Ser):
    id: int
    transaction_no: str
    type: str
    status: str
    transaction_date: date
    created_at: datetime
    reference_no: str | None
    counterparty: str | None
    warehouse_id: int
    warehouse_name: str
    created_by: int | None
    created_by_name: str | None
    line_count: int
    total_quantity: Decimal


class RecentTransactionsOut(_Ser):
    items: list[RecentTransaction]


class DistributionRow(_Ser):
    id: int
    name: str
    total_quantity: Decimal
    item_count: int


class StockDistributionOut(_Ser):
    by_warehouse: list[DistributionRow]
    by_category: list[DistributionRow]


# --- audit browsing (FR-AUD-02) ---


class AuditLogRow(BaseModel):
    id: int
    user_id: int | None
    username: str | None
    action: str
    entity_type: str | None
    entity_id: int | None
    changes: dict[str, Any] | None
    ip_address: str | None
    request_id: str | None
    created_at: datetime


class AuditLogList(BaseModel):
    items: list[AuditLogRow]
    page: int
    page_size: int
    total: int
