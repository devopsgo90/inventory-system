"""Shared reporting queries for the dashboard and export APIs (Phase 5).

Holds the building blocks that several endpoints read from: the total-stock
subquery, the low-stock statement (FR-ALERT-01 definition), the stock-card
event builder (T-408, reused by /exports/stock-card) and the dashboard
aggregates. Kept as plain functions over a Session, like the other services.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.item import Category, Item, Warehouse
from app.models.stock import StockLevel, StockTransaction, StockTransactionLine
from app.models.user import User
from app.schemas.transactions import StockCardRow

ZERO = Decimal("0")


def _dec(v: object) -> Decimal:
    return Decimal(str(v))


# total stock per item across all warehouses (item_id, total)
total_stock_sq = (
    select(
        StockLevel.item_id.label("item_id"),
        func.coalesce(func.sum(StockLevel.quantity), 0).label("total"),
    )
    .group_by(StockLevel.item_id)
    .subquery()
)


def low_stock_stmt(category_id: int | None = None):
    """Active items with min_stock > 0 and total stock <= min_stock."""
    stmt = (
        select(
            Item.id.label("item_id"),
            Item.sku,
            Item.name.label("item_name"),
            Item.unit,
            Category.name.label("category_name"),
            Item.min_stock,
            func.coalesce(total_stock_sq.c.total, 0).label("total"),
        )
        .join(Category, Category.id == Item.category_id)
        .outerjoin(total_stock_sq, total_stock_sq.c.item_id == Item.id)
        .where(
            Item.is_active,
            Item.min_stock > 0,
            func.coalesce(total_stock_sq.c.total, 0) <= Item.min_stock,
        )
    )
    if category_id is not None:
        stmt = stmt.where(Item.category_id == category_id)
    return stmt


def out_of_stock_stmt() -> Select[int]:
    """Active items whose total stock is zero (FR-DASH-01 'out of stock')."""
    return (
        select(Item.id)
        .outerjoin(total_stock_sq, total_stock_sq.c.item_id == Item.id)
        .where(Item.is_active, func.coalesce(total_stock_sq.c.total, 0) == 0)
    )


# --- T-501 dashboard aggregates ---


def summary_counts(db: Session, today: date) -> dict:
    active_items = db.scalar(select(func.count()).select_from(Item).where(Item.is_active)) or 0
    warehouses = (
        db.scalar(select(func.count()).select_from(Warehouse).where(Warehouse.is_active)) or 0
    )
    low = (
        db.scalar(select(func.count()).select_from(low_stock_stmt(None).order_by(None).subquery()))
        or 0
    )
    out = db.scalar(select(func.count()).select_from(out_of_stock_stmt().subquery())) or 0
    trx_today = db.execute(
        select(StockTransaction.type, func.count())
        .where(StockTransaction.transaction_date == today, StockTransaction.status == "posted")
        .group_by(StockTransaction.type)
    ).all()
    per_type = {str(t): int(c) for t, c in trx_today}
    return {
        "active_items": int(active_items),
        "warehouses": int(warehouses),
        "low_stock_items": int(low),
        "out_of_stock_items": int(out),
        "transactions_today_in": per_type.get("IN", 0),
        "transactions_today_out": per_type.get("OUT", 0),
    }


def movements_by_day(db: Session, days: int, today: date) -> list[dict]:
    """Daily in/out quantities and header counts, zero-filled (FR-DASH-02)."""
    start = date.fromordinal(today.toordinal() - (days - 1))
    posted = StockTransaction.status == "posted"
    rows = db.execute(
        select(
            StockTransaction.transaction_date,
            StockTransaction.type,
            func.sum(StockTransactionLine.quantity).label("qty"),
            func.count(func.distinct(StockTransaction.id)).label("trx"),
        )
        .join(StockTransactionLine, StockTransactionLine.transaction_id == StockTransaction.id)
        .where(posted, StockTransaction.transaction_date >= start)
        .where(StockTransaction.transaction_date <= today)
        .group_by(StockTransaction.transaction_date, StockTransaction.type)
    ).all()
    grid: dict[date, dict] = {
        date.fromordinal(start.toordinal() + i): {
            "date": date.fromordinal(start.toordinal() + i),
            "quantity_in": ZERO,
            "quantity_out": ZERO,
            "transactions_in": 0,
            "transactions_out": 0,
        }
        for i in range(days)
    }
    for d, ttype, qty, trx in rows:
        cell = grid.get(d)
        if cell is None:
            continue
        if str(ttype) == "IN":
            cell["quantity_in"] = _dec(qty)
            cell["transactions_in"] = int(trx)
        else:
            cell["quantity_out"] = _dec(qty)
            cell["transactions_out"] = int(trx)
    return [grid[k] for k in sorted(grid)]


def recent_transactions(db: Session, limit: int = 10) -> list[dict]:
    """Latest transaction headers with line aggregates (FR-DASH-03)."""
    agg = (
        select(
            StockTransactionLine.transaction_id.label("transaction_id"),
            func.count().label("line_count"),
            func.sum(StockTransactionLine.quantity).label("total_quantity"),
        )
        .group_by(StockTransactionLine.transaction_id)
        .subquery()
    )
    rows = db.execute(
        select(
            StockTransaction.id,
            StockTransaction.transaction_no,
            StockTransaction.type,
            StockTransaction.status,
            StockTransaction.transaction_date,
            StockTransaction.created_at,
            StockTransaction.reference_no,
            StockTransaction.counterparty,
            StockTransaction.warehouse_id,
            Warehouse.name,
            StockTransaction.created_by,
            User.username,
            func.coalesce(agg.c.line_count, 0),
            func.coalesce(agg.c.total_quantity, 0),
        )
        .join(Warehouse, Warehouse.id == StockTransaction.warehouse_id)
        .outerjoin(User, User.id == StockTransaction.created_by)
        .outerjoin(agg, agg.c.transaction_id == StockTransaction.id)
        .order_by(StockTransaction.created_at.desc(), StockTransaction.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": r[0],
            "transaction_no": r[1],
            "type": str(r[2]),
            "status": str(r[3]),
            "transaction_date": r[4],
            "created_at": r[5],
            "reference_no": r[6],
            "counterparty": r[7],
            "warehouse_id": r[8],
            "warehouse_name": r[9],
            "created_by": r[10],
            "created_by_name": r[11],
            "line_count": int(r[12]),
            "total_quantity": _dec(r[13]),
        }
        for r in rows
    ]


def stock_distribution(db: Session) -> dict:
    """Current stock grouped by warehouse and by category (FR-DASH-05)."""
    by_wh = db.execute(
        select(
            Warehouse.id,
            Warehouse.name,
            func.coalesce(func.sum(StockLevel.quantity), 0),
            func.count(func.distinct(StockLevel.item_id)),
        )
        .outerjoin(StockLevel, StockLevel.warehouse_id == Warehouse.id)
        .where(Warehouse.is_active)
        .group_by(Warehouse.id, Warehouse.name)
        .order_by(Warehouse.name)
    ).all()
    by_cat = db.execute(
        select(
            Category.id,
            Category.name,
            func.coalesce(func.sum(StockLevel.quantity), 0),
            func.count(func.distinct(StockLevel.item_id)),
        )
        .join(Item, Item.category_id == Category.id)
        .join(StockLevel, StockLevel.item_id == Item.id)
        .where(Category.is_active)
        .group_by(Category.id, Category.name)
        .order_by(Category.name)
    ).all()
    return {
        "by_warehouse": [
            {
                "id": wid,
                "name": wname,
                "total_quantity": _dec(qty),
                "item_count": int(cnt),
            }
            for wid, wname, qty, cnt in by_wh
        ],
        "by_category": [
            {
                "id": cid,
                "name": cname,
                "total_quantity": _dec(qty),
                "item_count": int(cnt),
            }
            for cid, cname, qty, cnt in by_cat
        ],
    }


# --- stock card (T-408 read used by /items/{id}/stock-card and exports) ---


def build_card_movements(
    db: Session, item_id: int, warehouse_id: int | None = None
) -> list[StockCardRow]:
    """Full event list for one item in posting order, running balance.

    A voided transaction contributes BOTH its original rows and a separate
    reversing event dated ``voided_at`` (REQUIREMENTS §5.3).
    """
    stmt = (
        select(
            StockTransaction.id,
            StockTransaction.transaction_no,
            StockTransaction.type,
            StockTransaction.status,
            StockTransaction.transaction_date,
            StockTransaction.created_at,
            StockTransaction.voided_at,
            StockTransaction.reference_no,
            StockTransaction.counterparty,
            StockTransaction.warehouse_id,
            Warehouse.name,
            StockTransactionLine.quantity,
            StockTransactionLine.notes,
        )
        .join(StockTransactionLine, StockTransactionLine.transaction_id == StockTransaction.id)
        .join(Warehouse, Warehouse.id == StockTransaction.warehouse_id)
        .where(StockTransactionLine.item_id == item_id)
    )
    if warehouse_id is not None:
        stmt = stmt.where(StockTransaction.warehouse_id == warehouse_id)
    rows = db.execute(
        stmt.order_by(
            StockTransaction.created_at, StockTransaction.id, StockTransactionLine.line_no
        )
    ).all()

    events: list[tuple] = []
    for (
        t_id,
        tno,
        ttype,
        tstatus,
        tdate,
        created_at,
        voided_at,
        ref,
        cp,
        wh_id,
        wh_name,
        qty,
        notes,
    ) in rows:
        sign = Decimal(1) if str(ttype) == "IN" else Decimal(-1)
        events.append(
            (
                created_at,
                t_id,
                tno,
                str(ttype),
                tstatus,
                tdate,
                sign * _dec(qty),
                ref,
                cp,
                wh_id,
                wh_name,
                None,
                notes,
            )
        )
        if str(tstatus) == "voided" and voided_at is not None:
            events.append(
                (
                    voided_at,
                    t_id,
                    tno,
                    f"{ttype}-VOID",
                    "voided",
                    voided_at.date(),
                    -sign * _dec(qty),
                    ref,
                    cp,
                    wh_id,
                    wh_name,
                    voided_at,
                    None,
                )
            )

    events.sort(key=lambda e: (e[0], e[1]))
    movements: list[StockCardRow] = []
    for ev in events:
        (t_id, tno, label, status, eff_date, delta, ref, cp, wh_id, wh_name, v_at, n) = ev[1:]
        last = movements[-1].balance if movements else ZERO
        movements.append(
            StockCardRow(
                transaction_id=t_id,
                transaction_no=tno,
                type=label,
                status=str(getattr(status, "value", status)),
                effective_date=eff_date,
                quantity=delta,
                balance=last + delta,
                warehouse_id=wh_id,
                warehouse_name=wh_name,
                reference_no=ref,
                counterparty=cp,
                voided_at=v_at,
                notes=n,
            )
        )
    return movements
