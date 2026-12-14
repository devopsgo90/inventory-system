"""Stock engine service (T-401..T-406, T-411, T-414).

Implements REQUIREMENTS §4.5 posting flow in ONE database transaction:

1. validate; 2. idempotency replay; 3. ensure stock rows; 4. lock them
``FOR UPDATE`` ordered by item id (deadlock-free, NFR-04); 5. stock-out
shortage check listing EVERY short line; 6. daily counter number under a
row lock; 7. header+lines+balances+audit; 8. caller commits.

The CHECK(quantity >= 0) constraint stays the final safety net, but every
path checks explicitly so the error is a clean 409, not a DB blowup.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import Request
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequest, Conflict, InsufficientStock, NotFound
from app.models.item import Item, Warehouse
from app.models.stock import (
    StockLevel,
    StockTransaction,
    StockTransactionLine,
    TransactionCounter,
    TransactionStatus,
)
from app.schemas.transactions import TransactionPost
from app.services import audit

ZERO = Decimal("0")


def _dec(v: object) -> Decimal:
    """Model columns are annotated float but store Decimal; normalise."""
    return Decimal(str(v))


def _q3(v: Decimal | float) -> Decimal:
    return Decimal(str(v)).quantize(Decimal("0.001"))


def _today_local() -> date:
    tz = ZoneInfo(get_settings().app_timezone)
    return datetime.now(tz).date()


# --- T-401: per-type, per-day counter under row lock ---


def next_transaction_no(db: Session, trx_type: str, on_date: date) -> str:
    stmt = (
        pg_insert(TransactionCounter)
        .values(type=trx_type, counter_date=on_date, last_value=0)
        .on_conflict_do_nothing(index_elements=["type", "counter_date"])
    )
    db.execute(stmt)
    row = db.execute(
        select(TransactionCounter)
        .where(TransactionCounter.type == trx_type, TransactionCounter.counter_date == on_date)
        .with_for_update()
    ).scalar_one()
    row.last_value += 1
    return f"{trx_type}-{on_date:%Y%m%d}-{row.last_value:04d}"


# --- T-402: posting ---


def _validate_postables(db: Session, payload: TransactionPost) -> list[Item]:
    if payload.transaction_date > _today_local():
        raise BadRequest("Transaction date cannot be in the future")  # FR-TRX-06
    wh = db.get(Warehouse, payload.warehouse_id)
    if wh is None:
        raise BadRequest("warehouse_id does not exist")
    if not wh.is_active:
        raise BadRequest("Warehouse is inactive")  # FR-WH-02
    items = db.scalars(select(Item).where(Item.id.in_([ln.item_id for ln in payload.lines]))).all()
    found = {i.id: i for i in items}
    for ln in payload.lines:
        item = found.get(ln.item_id)
        if item is None:
            raise BadRequest(f"item_id {ln.item_id} does not exist")
        if not item.is_active:
            raise BadRequest(f"Item {item.sku} is inactive and cannot be posted")
    return [found[ln.item_id] for ln in payload.lines]


def find_idempotent(db: Session, actor_id: int, key: uuid.UUID | None) -> StockTransaction | None:
    if key is None:
        return None
    return db.scalar(
        select(StockTransaction).where(
            StockTransaction.created_by == actor_id,
            StockTransaction.idempotency_key == key,
        )
    )


def post(
    db: Session,
    request: Request,
    actor,
    trx_type: str,
    payload: TransactionPost,
    idempotency_key: uuid.UUID | None,
):
    """Returns (transaction, replayed). Caller's session commits."""
    # 2. replay first — no writes at all for retries (FR-TRX-09)
    existing = find_idempotent(db, actor.id, idempotency_key)
    if existing is not None:
        return existing, True

    items = _validate_postables(db, payload)  # 1.

    order = sorted({it.id for it in items})  # 3. ensure stock rows
    wh_id = payload.warehouse_id
    for item_id in order:
        db.execute(
            pg_insert(StockLevel)
            .values(item_id=item_id, warehouse_id=wh_id, quantity=ZERO)
            .on_conflict_do_nothing(index_elements=["item_id", "warehouse_id"])
        )

    levels = db.scalars(  # 4. ordered row locks (NFR-04 deadlock-free)
        select(StockLevel)
        .where(StockLevel.warehouse_id == wh_id, StockLevel.item_id.in_(order))
        .order_by(StockLevel.item_id)
        .with_for_update()
    ).all()
    stock = {lv.item_id: lv for lv in levels}

    if trx_type == "OUT":  # 5. every short line is reported (FR-TRX-04)
        shorts = []
        for ln in payload.lines:
            have = _dec(stock[ln.item_id].quantity)
            if have < _q3(ln.quantity):
                item = next(i for i in items if i.id == ln.item_id)
                shorts.append(
                    {
                        "item_id": item.id,
                        "sku": item.sku,
                        "name": item.name,
                        "requested": str(ln.quantity),
                        "available": format(have, "f"),
                    }
                )
        if shorts:
            db.rollback()
            raise InsufficientStock("Insufficient stock for one or more lines", details=shorts)

    trx_no = next_transaction_no(db, trx_type, payload.transaction_date)  # 6.

    sign = Decimal(1) if trx_type == "IN" else Decimal(-1)
    trx = StockTransaction(
        transaction_no=trx_no,
        type=trx_type,
        status="posted",
        warehouse_id=wh_id,
        transaction_date=payload.transaction_date,
        reference_no=payload.reference_no,
        counterparty=payload.counterparty,
        notes=payload.notes,
        idempotency_key=idempotency_key,
        created_by=actor.id,
    )
    db.add(trx)
    try:
        db.flush()  # 7. header, then lines + balances
    except IntegrityError:  # concurrent identical idempotency key
        db.rollback()
        dup = find_idempotent(db, actor.id, idempotency_key)
        if dup is None:
            raise
        return dup, True

    for line_no, ln in enumerate(payload.lines, start=1):
        level = stock[ln.item_id]
        new_q = _q3(_dec(level.quantity) + sign * _dec(ln.quantity))
        if new_q < ZERO:
            db.rollback()
            raise InsufficientStock(
                "Insufficient stock", details=[{"item_id": ln.item_id, "available": "0"}]
            )
        level.quantity = new_q  # type: ignore[assignment]  # Decimal-backed Numeric
        db.add(
            StockTransactionLine(
                transaction_id=trx.id,
                line_no=line_no,
                item_id=ln.item_id,
                quantity=_q3(ln.quantity),
                balance_after=new_q,
                notes=ln.notes,
            )
        )
    audit.record(
        db,
        action="transaction_post",
        user_id=actor.id,
        entity_type="stock_transaction",
        entity_id=trx.id,
        changes={
            "transaction_no": trx_no,
            "type": trx_type,
            "warehouse_id": wh_id,
            "lines": len(payload.lines),
        },
        request=request,
    )
    return trx, False


# --- T-406: void ---


def void(db: Session, request: Request, actor, trx_id: int, reason: str):
    trx = db.execute(
        select(StockTransaction).where(StockTransaction.id == trx_id).with_for_update()
    ).scalar_one_or_none()
    if trx is None:
        raise NotFound("Transaction not found")
    if trx.status != "posted":
        raise Conflict("Transaction is already voided")

    lines = db.scalars(
        select(StockTransactionLine)
        .where(StockTransactionLine.transaction_id == trx.id)
        .order_by(StockTransactionLine.item_id)
    ).all()
    item_ids = sorted({ln.item_id for ln in lines})
    levels = db.scalars(
        select(StockLevel)
        .where(StockLevel.warehouse_id == trx.warehouse_id, StockLevel.item_id.in_(item_ids))
        .order_by(StockLevel.item_id)
        .with_for_update()
    ).all()
    stock = {lv.item_id: lv for lv in levels}

    # reversal: posted IN takes stock back out; OUT puts it back in
    sign = Decimal(-1) if trx.type == "IN" else Decimal(1)
    shortages = []
    if sign < 0:
        for ln in lines:
            projected = _dec(stock[ln.item_id].quantity) + sign * _dec(ln.quantity)
            if projected < ZERO:
                item = db.get(Item, ln.item_id)
                shortages.append(
                    {
                        "item_id": ln.item_id,
                        "sku": item.sku if item else None,
                        "needed": format(ln.quantity, "f"),
                        "available": format(stock[ln.item_id].quantity, "f"),
                    }
                )
    if shortages:
        db.rollback()
        raise InsufficientStock("Voiding would make stock negative", details=shortages)  # FR-TRX-08

    for ln in lines:
        lv = stock[ln.item_id]
        lv.quantity = _q3(_dec(lv.quantity) + sign * _dec(ln.quantity))  # type: ignore[assignment]

    now = datetime.now(UTC)
    trx.status = TransactionStatus.voided
    trx.voided_by = actor.id
    trx.voided_at = now
    trx.void_reason = reason
    audit.record(
        db,
        action="transaction_void",
        user_id=actor.id,
        entity_type="stock_transaction",
        entity_id=trx.id,
        changes={"transaction_no": trx.transaction_no, "reason": reason},
        request=request,
    )
    return trx


# --- T-414: reconciliation (ledger sum vs maintained balances) ---

_LEDGER = (
    select(
        StockTransactionLine.item_id.label("item_id"),
        StockTransaction.warehouse_id.label("warehouse_id"),
        func.sum(
            case((StockTransaction.type == "IN", Decimal(1)), else_=Decimal(-1))
            * StockTransactionLine.quantity
        ).label("ledger"),
    )
    .join(StockTransaction, StockTransaction.id == StockTransactionLine.transaction_id)
    .where(StockTransaction.status == "posted")
    .group_by(StockTransactionLine.item_id, StockTransaction.warehouse_id)
    .subquery()
)


def reconciliation_drift(db: Session) -> list[dict]:
    rows = db.execute(
        select(
            StockLevel.item_id,
            StockLevel.warehouse_id,
            StockLevel.quantity,
            func.coalesce(_LEDGER.c.ledger, ZERO).label("ledger"),
        ).outerjoin(
            _LEDGER,
            (StockLevel.item_id == _LEDGER.c.item_id)
            & (StockLevel.warehouse_id == _LEDGER.c.warehouse_id),
        )
    ).all()
    return [
        {"item_id": iid, "warehouse_id": wid, "balance": str(qty), "ledger": str(led)}
        for iid, wid, qty, led in rows
        if qty != led
    ]


def ensure_stock_row(db: Session, item_id: int, warehouse_id: int) -> None:
    db.execute(
        pg_insert(StockLevel)
        .values(item_id=item_id, warehouse_id=warehouse_id, quantity=ZERO)
        .on_conflict_do_nothing(index_elements=["item_id", "warehouse_id"])
    )
