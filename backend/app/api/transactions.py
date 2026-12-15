"""Stock transaction endpoints (T-403..T-408)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import func, or_, select

from app.core.errors import BadRequest
from app.core.pagination import PageParams, apply_pagination, apply_sort
from app.deps import CurrentUser, DbSession, require_permission
from app.models.item import Item, Warehouse
from app.models.stock import StockTransaction, StockTransactionLine
from app.schemas.transactions import (
    LineOut,
    StockCardOut,
    StockCardRow,
    TransactionList,
    TransactionOut,
    TransactionPost,
    VoidRequest,
)
from app.services import reporting
from app.services import stock as engine

router = APIRouter(prefix="/transactions", tags=["transactions"])


def _parse_idempotency(value: str | None) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise BadRequest("Idempotency-Key must be a UUID") from exc


def _s(v: object) -> str:
    """DB gives plain strings, a freshly written ORM attr gives enum members."""
    return str(getattr(v, "value", v))


def _to_out(db: DbSession, trx: StockTransaction) -> dict:
    rows = db.execute(
        select(
            StockTransactionLine.line_no,
            StockTransactionLine.item_id,
            Item.sku,
            Item.name,
            Item.unit,
            StockTransactionLine.quantity,
            StockTransactionLine.balance_after,
            StockTransactionLine.notes,
        )
        .join(Item, Item.id == StockTransactionLine.item_id)
        .where(StockTransactionLine.transaction_id == trx.id)
        .order_by(StockTransactionLine.line_no)
    ).all()
    wh = db.get(Warehouse, trx.warehouse_id)
    return {
        "id": trx.id,
        "transaction_no": trx.transaction_no,
        "type": _s(trx.type),
        "status": _s(trx.status),
        "warehouse_id": trx.warehouse_id,
        "warehouse_name": wh.name if wh else "",
        "transaction_date": trx.transaction_date,
        "reference_no": trx.reference_no,
        "counterparty": trx.counterparty,
        "notes": trx.notes,
        "idempotency_key": str(trx.idempotency_key) if trx.idempotency_key else None,
        "created_by": trx.created_by,
        "created_at": trx.created_at,
        "voided_by": trx.voided_by,
        "voided_at": trx.voided_at,
        "void_reason": trx.void_reason,
        "lines": [
            LineOut(
                line_no=r[0],
                item_id=r[1],
                sku=r[2],
                item_name=r[3],
                unit=r[4],
                quantity=r[5],
                balance_after=r[6],
                notes=r[7],
            )
            for r in rows
        ],
    }


@router.post(
    "/stock-in",
    response_model=TransactionOut,
    name="stock_in",
    dependencies=[Depends(require_permission("stock_in:create"))],
)
def create_stock_in(
    payload: TransactionPost,
    request: Request,
    response: Response,
    db: DbSession,
    actor: CurrentUser,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """FR-TRX-01: post a Stock In; optional Idempotency-Key header replays safely."""
    trx, replayed = engine.post(
        db, request, actor, "IN", payload, _parse_idempotency(idempotency_key)
    )
    if not replayed:
        response.status_code = 201
    return TransactionOut.model_validate(_to_out(db, trx))


@router.post(
    "/stock-out",
    response_model=TransactionOut,
    name="stock_out",
    dependencies=[Depends(require_permission("stock_out:create"))],
)
def create_stock_out(
    payload: TransactionPost,
    request: Request,
    response: Response,
    db: DbSession,
    actor: CurrentUser,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """FR-TRX-01/04: post a Stock Out; 409 lists every short line."""
    trx, replayed = engine.post(
        db, request, actor, "OUT", payload, _parse_idempotency(idempotency_key)
    )
    if not replayed:
        response.status_code = 201
    return TransactionOut.model_validate(_to_out(db, trx))


@router.post(
    "/{trx_id}/void",
    response_model=TransactionOut,
    dependencies=[Depends(require_permission("transaction:void"))],
)
def void_transaction(
    trx_id: int, payload: VoidRequest, request: Request, db: DbSession, actor: CurrentUser
):
    """FR-TRX-08: void a posted transaction; the reversal keeps the record."""
    trx = engine.void(db, request, actor, trx_id, payload.reason)
    return TransactionOut.model_validate(_to_out(db, trx))


@router.get(
    "",
    response_model=TransactionList,
    dependencies=[Depends(require_permission("transaction:view"))],
)
def list_transactions(
    db: DbSession,
    page: Annotated[PageParams, Depends()],
    sort: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    type: str | None = Query(default=None, pattern="^(IN|OUT)$"),
    warehouse_id: int | None = Query(default=None),
    status: str | None = Query(default=None, pattern="^(posted|voided)$"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    created_by: int | None = Query(default=None),
    item_id: int | None = Query(default=None),
):
    """FR-HIST-01: paged transaction history with filters and search."""
    stmt = select(StockTransaction)
    if type:
        stmt = stmt.where(StockTransaction.type == type)
    if status:
        stmt = stmt.where(StockTransaction.status == status)
    if warehouse_id is not None:
        stmt = stmt.where(StockTransaction.warehouse_id == warehouse_id)
    if date_from:
        stmt = stmt.where(StockTransaction.transaction_date >= date_from)
    if date_to:
        stmt = stmt.where(StockTransaction.transaction_date <= date_to)
    if created_by is not None:
        stmt = stmt.where(StockTransaction.created_by == created_by)
    if item_id is not None:  # FR-HIST-02 filter by item
        stmt = stmt.where(
            StockTransaction.id.in_(
                select(StockTransactionLine.transaction_id).where(
                    StockTransactionLine.item_id == item_id
                )
            )
        )
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            or_(
                StockTransaction.transaction_no.ilike(like),
                StockTransaction.reference_no.ilike(like),
                StockTransaction.counterparty.ilike(like),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    stmt = apply_sort(
        stmt,
        {
            "transaction_date": StockTransaction.transaction_date,
            "created_at": StockTransaction.created_at,
            "transaction_no": StockTransaction.transaction_no,
        },
        sort,
        "-created_at",
    )
    stmt = apply_pagination(stmt, page)
    txrs = db.scalars(stmt).all()
    return TransactionList(
        items=[TransactionOut.model_validate(_to_out(db, t)) for t in txrs],
        page=page.page,
        page_size=page.page_size,
        total=total,
    )


@router.get(
    "/{trx_id}",
    response_model=TransactionOut,
    dependencies=[Depends(require_permission("transaction:view"))],
)
def transaction_detail(trx_id: int, db: DbSession):
    """FR-HIST-02: one transaction header with its lines."""
    trx = db.get(StockTransaction, trx_id)
    if trx is None:
        from app.core.errors import NotFound

        raise NotFound("Transaction not found")
    return TransactionOut.model_validate(_to_out(db, trx))


# --- T-408 stock card (lives under /items, declared here for engine reuse) ---

card_router = APIRouter(prefix="/items", tags=["items"])


@card_router.get(
    "/{item_id}/stock-card",
    response_model=StockCardOut,
    dependencies=[Depends(require_permission("transaction:view"))],
)
def stock_card(
    item_id: int,
    db: DbSession,
    warehouse_id: int | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
):
    """FR-HIST-03: per-item ledger with running balance and void rows."""
    item = db.get(Item, item_id)
    if item is None:
        from app.core.errors import NotFound

        raise NotFound("Item not found")

    movements = reporting.build_card_movements(db, item_id, warehouse_id)

    def in_window(m: StockCardRow) -> bool:
        return not (
            (date_from and m.effective_date < date_from) or (date_to and m.effective_date > date_to)
        )

    filtered = [m for m in movements if in_window(m)]
    balance = movements[-1].balance if movements else Decimal(0)
    return StockCardOut(item_id=item_id, sku=item.sku, balance=balance, movements=filtered)
