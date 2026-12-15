"""Excel export endpoints (T-503..T-506, FR-EXP-01..07).

Every export mirrors the filters of its list endpoint (no pagination, the
only limit being EXPORT_MAX_ROWS) and answers with an .xlsx attachment
built by app.services.excel. Permission: report:export AND the underlying
view permission, matching the §6.2 API table. The row count is checked
before the file is assembled, so the cap produces a clean API error
instead of a silently truncated workbook.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequest, NotFound
from app.deps import CurrentUser, DbSession, require_permission
from app.models.item import Category, Item, Warehouse
from app.models.stock import StockLevel, StockTransaction, StockTransactionLine
from app.models.user import User
from app.services import reporting
from app.services.excel import (
    XLSX_MEDIA_TYPE,
    ExportRowLimit,
    base_meta,
    build_xlsx,
    stamp_filename,
)

router = APIRouter(prefix="/exports", tags=["exports"], default_response_class=Response)

_export = Depends(require_permission("report:export"))
_item_view = Depends(require_permission("item:view"))
_stock_view = Depends(require_permission("stock:view"))
_trx_view = Depends(require_permission("transaction:view"))

_XLSX_RESPONSES: dict[Any, Any] = {
    200: {"content": {XLSX_MEDIA_TYPE: {}}, "description": ".xlsx attachment"}
}


def _check_cap(count: int) -> None:
    cap = get_settings().export_max_rows
    if count > cap:
        raise ExportRowLimit(
            f"Export exceeds the {cap:,} row limit ({count:,} rows match). "
            "Narrow the filters (date range, warehouse, category) and try again."
        )


def _meta(user: User, report: str, filters: dict[str, Any], rows: int) -> dict[str, str]:
    meta = base_meta(report, user.username, filters)
    meta["Data rows"] = f"{rows:,}"
    return meta


# --- T-503: items (FR-EXP-01) ---

_ITEM_HEADERS = [
    "SKU",
    "Name",
    "Category",
    "Unit",
    "Min Stock",
    "Total Stock",
    "Active",
    "Barcode",
    "Created At",
]


@router.get("/items", dependencies=[_export, _item_view], responses=_XLSX_RESPONSES)
def export_items(
    db: DbSession,
    user: CurrentUser,
    search: str | None = Query(default=None, max_length=100),
    category_id: int | None = Query(default=None),
    active: bool | None = Query(default=None),
    low_stock: bool | None = Query(default=None),
):
    """FR-EXP-01: item master, honouring the current /items filters."""
    total_sq = reporting.total_stock_sq
    stmt = (
        select(
            Item.sku,
            Item.name,
            Category.name,
            Item.unit,
            Item.min_stock,
            func.coalesce(total_sq.c.total, 0),
            Item.is_active,
            Item.barcode,
            Item.created_at,
        )
        .join(Category, Category.id == Item.category_id)
        .outerjoin(total_sq, total_sq.c.item_id == Item.id)
    )
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            or_(Item.sku.ilike(like), Item.name.ilike(like), Item.barcode.ilike(like))
        )
    if category_id is not None:
        stmt = stmt.where(Item.category_id == category_id)
    if active is not None:
        stmt = stmt.where(Item.is_active.is_(active))
    if low_stock:
        stmt = stmt.where(Item.min_stock > 0, total_sq.c.total <= Item.min_stock)
    stmt = stmt.order_by(Item.sku)

    _check_cap(_row_count(db, stmt))
    rows = [tuple(r) for r in db.execute(stmt)]
    payload = build_xlsx(
        sheet_name="Items",
        headers=_ITEM_HEADERS,
        rows=rows,
        meta=_meta(
            user,
            "Item master",
            {
                "search": search,
                "category_id": category_id,
                "active": active,
                "low_stock": low_stock,
            },
            len(rows),
        ),
    )
    return _attachment("items", payload)


# --- T-504: current stock (FR-EXP-02) ---

_STOCK_HEADERS = ["SKU", "Item", "Warehouse", "Unit", "Quantity", "Min Stock"]


@router.get("/stock", dependencies=[_export, _stock_view], responses=_XLSX_RESPONSES)
def export_stock(
    db: DbSession,
    user: CurrentUser,
    warehouse_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
):
    """FR-EXP-02: current stock per item x warehouse, same filters as /stock."""
    stmt = (
        select(Item.sku, Item.name, Warehouse.name, Item.unit, StockLevel.quantity, Item.min_stock)
        .join(Item, Item.id == StockLevel.item_id)
        .join(Warehouse, Warehouse.id == StockLevel.warehouse_id)
        .where(StockLevel.quantity != 0)
    )
    if warehouse_id is not None:
        stmt = stmt.where(StockLevel.warehouse_id == warehouse_id)
    if category_id is not None:
        stmt = stmt.where(Item.category_id == category_id)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(or_(Item.sku.ilike(like), Item.name.ilike(like)))
    stmt = stmt.order_by(Item.sku, Warehouse.name)

    _check_cap(_row_count(db, stmt))
    rows = [tuple(r) for r in db.execute(stmt)]
    payload = build_xlsx(
        sheet_name="Stock",
        headers=_STOCK_HEADERS,
        rows=rows,
        meta=_meta(
            user,
            "Current stock",
            {"warehouse_id": warehouse_id, "category_id": category_id, "search": search},
            len(rows),
        ),
    )
    return _attachment("stock", payload)


# --- T-505: transaction history (FR-EXP-03), one row per line ---

_TRX_HEADERS = [
    "Transaction No",
    "Type",
    "Status",
    "Date",
    "Warehouse",
    "Reference",
    "Counterparty",
    "Line",
    "SKU",
    "Item",
    "Unit",
    "Quantity",
    "Balance After",
    "Line Notes",
    "Notes",
    "Posted By",
    "Posted At",
    "Voided At",
    "Void Reason",
]


@router.get("/transactions", dependencies=[_export, _trx_view], responses=_XLSX_RESPONSES)
def export_transactions(
    db: DbSession,
    user: CurrentUser,
    date_from: date = Query(),
    date_to: date = Query(),
    type: str | None = Query(default=None, pattern="^(IN|OUT)$"),
    status: str | None = Query(default=None, pattern="^(posted|voided)$"),
    warehouse_id: int | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
):
    """FR-EXP-03: transaction history, one row per line; date range required."""
    if date_from > date_to:
        raise BadRequest("date_from must be on or before date_to")
    stmt = (
        select(
            StockTransaction.transaction_no,
            StockTransaction.type,
            StockTransaction.status,
            StockTransaction.transaction_date,
            Warehouse.name,
            StockTransaction.reference_no,
            StockTransaction.counterparty,
            StockTransactionLine.line_no,
            Item.sku,
            Item.name,
            Item.unit,
            StockTransactionLine.quantity,
            StockTransactionLine.balance_after,
            StockTransactionLine.notes,
            StockTransaction.notes,
            User.username,
            StockTransaction.created_at,
            StockTransaction.voided_at,
            StockTransaction.void_reason,
        )
        .join(StockTransactionLine, StockTransactionLine.transaction_id == StockTransaction.id)
        .join(Item, Item.id == StockTransactionLine.item_id)
        .join(Warehouse, Warehouse.id == StockTransaction.warehouse_id)
        .outerjoin(User, User.id == StockTransaction.created_by)
        .where(
            StockTransaction.transaction_date >= date_from,
            StockTransaction.transaction_date <= date_to,
        )
    )
    if type:
        stmt = stmt.where(StockTransaction.type == type)
    if status:
        stmt = stmt.where(StockTransaction.status == status)
    if warehouse_id is not None:
        stmt = stmt.where(StockTransaction.warehouse_id == warehouse_id)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            or_(
                StockTransaction.transaction_no.ilike(like),
                StockTransaction.reference_no.ilike(like),
                StockTransaction.counterparty.ilike(like),
            )
        )
    stmt = stmt.order_by(
        StockTransaction.transaction_date, StockTransaction.id, StockTransactionLine.line_no
    )

    _check_cap(_row_count(db, stmt))
    rows = [tuple(r) for r in db.execute(stmt)]
    payload = build_xlsx(
        sheet_name="Transactions",
        headers=_TRX_HEADERS,
        rows=rows,
        meta=_meta(
            user,
            "Transaction history",
            {
                "date_from": str(date_from),
                "date_to": str(date_to),
                "type": type,
                "status": status,
                "warehouse_id": warehouse_id,
                "search": search,
            },
            len(rows),
        ),
    )
    return _attachment("transactions", payload)


# --- T-506: low stock + stock card (FR-EXP-04, FR-EXP-05) ---

_LOW_HEADERS = ["SKU", "Item", "Category", "Unit", "Min Stock", "Total Stock", "Shortage"]


@router.get("/low-stock", dependencies=[_export, _stock_view], responses=_XLSX_RESPONSES)
def export_low_stock(
    db: DbSession,
    user: CurrentUser,
    category_id: int | None = Query(default=None),
):
    """FR-EXP-04: low-stock list with shortage quantities."""
    rows = []
    for r in db.execute(reporting.low_stock_stmt(category_id).order_by(Item.sku)):
        shortage = r.min_stock - r.total
        rows.append(
            (
                r.sku,
                r.item_name,
                r.category_name,
                r.unit,
                r.min_stock,
                r.total,
                shortage if shortage > 0 else Decimal(0),
            )
        )
    _check_cap(len(rows))
    payload = build_xlsx(
        sheet_name="Low Stock",
        headers=_LOW_HEADERS,
        rows=rows,
        meta=_meta(user, "Low stock", {"category_id": category_id}, len(rows)),
    )
    return _attachment("low-stock", payload)


_CARD_HEADERS = [
    "Date",
    "Transaction No",
    "Type",
    "Status",
    "Quantity",
    "Balance",
    "Warehouse",
    "Reference",
    "Counterparty",
    "Voided At",
    "Notes",
]


@router.get("/stock-card/{item_id}", dependencies=[_export, _trx_view], responses=_XLSX_RESPONSES)
def export_stock_card(
    item_id: int,
    db: DbSession,
    user: CurrentUser,
    warehouse_id: int | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
):
    """FR-EXP-05: stock card of one item, same rows as the JSON endpoint."""
    item = db.get(Item, item_id)
    if item is None:
        raise NotFound("Item not found")
    movements = reporting.build_card_movements(db, item_id, warehouse_id)
    rows = [
        (
            m.effective_date,
            m.transaction_no,
            m.type,
            m.status,
            m.quantity,
            m.balance,
            m.warehouse_name,
            m.reference_no,
            m.counterparty,
            m.voided_at,
            m.notes,
        )
        for m in movements
        if not (
            (date_from and m.effective_date < date_from) or (date_to and m.effective_date > date_to)
        )
    ]
    _check_cap(len(rows))
    payload = build_xlsx(
        sheet_name=f"Card {item.sku}"[:31],
        headers=_CARD_HEADERS,
        rows=rows,
        meta=_meta(
            user,
            f"Stock card {item.sku} — {item.name}",
            {
                "warehouse_id": warehouse_id,
                "date_from": str(date_from) if date_from else None,
                "date_to": str(date_to) if date_to else None,
            },
            len(rows),
        ),
    )
    return _attachment(f"stock-card-{item.sku}", payload)


# --- shared helpers ---


def _row_count(db: Session, stmt) -> int:
    return int(db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)


def _attachment(base: str, payload: bytes) -> Response:
    return Response(
        content=payload,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{stamp_filename(base)}"'},
    )
