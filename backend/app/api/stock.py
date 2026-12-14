"""Current-stock reads (T-409, T-410): /stock, availability, low, low/count."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from app.core.pagination import PageParams, apply_pagination, apply_sort
from app.deps import DbSession, require_permission
from app.models.item import Category, Item, Warehouse
from app.models.stock import StockLevel
from app.schemas.transactions import (
    AvailabilityOut,
    LowStockCount,
    LowStockList,
    LowStockRow,
    StockList,
    StockRow,
)

router = APIRouter(prefix="/stock", tags=["stock"])

_view = Depends(require_permission("stock:view"))

# balance joined with its item/warehouse for naming
_stock_q = (
    select(
        StockLevel.item_id,
        Item.sku,
        Item.name.label("item_name"),
        Item.unit,
        Item.min_stock,
        Item.is_active.label("item_active"),
        StockLevel.warehouse_id,
        Warehouse.name.label("warehouse_name"),
        Warehouse.is_active.label("wh_active"),
        StockLevel.quantity,
    )
    .join(Item, Item.id == StockLevel.item_id)
    .join(Warehouse, Warehouse.id == StockLevel.warehouse_id)
    .subquery()
)

_total_stock = (
    select(
        StockLevel.item_id.label("item_id"),
        func.coalesce(func.sum(StockLevel.quantity), 0).label("total"),
    )
    .group_by(StockLevel.item_id)
    .subquery()
)


@router.get("", response_model=StockList, dependencies=[_view])
def list_stock(
    db: DbSession,
    page: Annotated[PageParams, Depends()],
    sort: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    warehouse_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
):
    stmt = select(_stock_q).where(_stock_q.c.quantity != 0)
    if warehouse_id is not None:
        stmt = stmt.where(_stock_q.c.warehouse_id == warehouse_id)
    if category_id is not None:
        stmt = stmt.where(
            _stock_q.c.item_id.in_(select(Item.id).where(Item.category_id == category_id))
        )
    if search:
        like = f"%{search}%"
        stmt = stmt.where(or_(_stock_q.c.sku.ilike(like), _stock_q.c.item_name.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    stmt = apply_sort(
        stmt,
        {
            "sku": _stock_q.c.sku,
            "item_name": _stock_q.c.item_name,
            "quantity": _stock_q.c.quantity,
            "warehouse_name": _stock_q.c.warehouse_name,
        },
        sort,
        "sku",
    )
    stmt = apply_pagination(stmt, page)
    rows = db.execute(stmt).all()
    return StockList(
        items=[
            StockRow(
                item_id=r.item_id,
                sku=r.sku,
                item_name=r.item_name,
                unit=r.unit,
                warehouse_id=r.warehouse_id,
                warehouse_name=r.warehouse_name,
                quantity=r.quantity,
                min_stock=r.min_stock,
            )
            for r in rows
        ],
        page=page.page,
        page_size=page.page_size,
        total=total,
    )


@router.get("/availability", response_model=AvailabilityOut, dependencies=[_view])
def availability(
    db: DbSession,
    item_id: int = Query(gt=0),
    warehouse_id: int = Query(gt=0),
):
    row = db.execute(
        select(StockLevel.quantity, Item.unit)
        .join(Item, Item.id == StockLevel.item_id)
        .where(StockLevel.item_id == item_id, StockLevel.warehouse_id == warehouse_id)
    ).first()
    if row is None:
        item = db.get(Item, item_id)
        if item is None:
            from app.core.errors import NotFound

            raise NotFound("Item not found")
        return AvailabilityOut(
            item_id=item_id, warehouse_id=warehouse_id, quantity=Decimal(0), unit=item.unit
        )
    return AvailabilityOut(item_id=item_id, warehouse_id=warehouse_id, quantity=row[0], unit=row[1])


def _low_stmt(category_id: int | None):
    stmt = (
        select(
            Item.id.label("item_id"),
            Item.sku,
            Item.name.label("item_name"),
            Item.unit,
            Category.name.label("category_name"),
            Item.min_stock,
            func.coalesce(_total_stock.c.total, 0).label("total"),
        )
        .join(Category, Category.id == Item.category_id)
        .outerjoin(_total_stock, _total_stock.c.item_id == Item.id)
        .where(
            Item.is_active,
            Item.min_stock > 0,
            func.coalesce(_total_stock.c.total, 0) <= Item.min_stock,
        )
    )
    if category_id is not None:
        stmt = stmt.where(Item.category_id == category_id)
    return stmt


@router.get("/low", response_model=LowStockList, dependencies=[_view])
def low_stock(
    db: DbSession,
    page: Annotated[PageParams, Depends()],
    sort: str | None = Query(default=None, max_length=50),
    category_id: int | None = Query(default=None),
):
    base = _low_stmt(category_id)
    total = db.scalar(select(func.count()).select_from(base.order_by(None).subquery())) or 0
    stmt = base
    key = (sort or "sku").lstrip("-")
    desc = (sort or "").startswith("-")
    # order by source expressions carrying the same labels (Select has no .c)
    colmap = {
        "sku": Item.sku,
        "item_name": Item.name,
        "min_stock": Item.min_stock,
        "total": func.coalesce(_total_stock.c.total, 0),
    }
    col = colmap.get(key, Item.sku)
    stmt = stmt.order_by(col.desc() if desc else col.asc())
    stmt = apply_pagination(stmt, page)
    rows = db.execute(stmt).all()
    items = []
    for r in rows:
        shortage = r.min_stock - r.total
        items.append(
            LowStockRow(
                item_id=r.item_id,
                sku=r.sku,
                item_name=r.item_name,
                unit=r.unit,
                category_name=r.category_name,
                min_stock=r.min_stock,
                total_stock=r.total,
                shortage=shortage if shortage > 0 else Decimal(0),
            )
        )
    return LowStockList(items=items, page=page.page, page_size=page.page_size, total=total)


@router.get("/low/count", response_model=LowStockCount, dependencies=[_view])
def low_stock_count(db: DbSession):
    low = (
        db.scalar(select(func.count()).select_from(_low_stmt(None).order_by(None).subquery())) or 0
    )
    out = (
        db.scalar(
            select(func.count()).select_from(
                select(Item.id)
                .outerjoin(_total_stock, _total_stock.c.item_id == Item.id)
                .where(Item.is_active, func.coalesce(_total_stock.c.total, 0) == 0)
                .subquery()
            )
        )
        or 0
    )
    return LowStockCount(low=int(low), out_of_stock=int(out))
