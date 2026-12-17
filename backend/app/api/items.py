"""Items API (T-303, T-304; item photos post-v1)."""

from __future__ import annotations

import hashlib
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, or_, select

from app.core.pagination import PageParams, apply_pagination, apply_sort
from app.deps import DbSession, require_permission
from app.models.item import Item, ItemPhoto, Warehouse
from app.models.stock import StockLevel, StockTransaction, StockTransactionLine
from app.schemas import master as sc
from app.services import master

router = APIRouter(prefix="/items", tags=["items"])

_item_view = Depends(require_permission("item:view"))
_item_manage = Depends(require_permission("item:manage"))

# aggregated stock per item (subquery joined outer)
_stock_sum = (
    select(
        StockLevel.item_id.label("item_id"),
        func.coalesce(func.sum(StockLevel.quantity), 0).label("total_stock"),
    )
    .group_by(StockLevel.item_id)
    .subquery()
)


@router.get("", response_model=sc.ItemList, dependencies=[_item_view])
def list_items(
    db: DbSession,
    page: Annotated[PageParams, Depends()],
    sort: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    category_id: int | None = Query(default=None),
    active: bool | None = Query(default=None),
    low_stock: bool | None = Query(default=None),
):
    """FR-ITEM-02: paged item search with filters and total-stock column."""
    stmt = (
        select(
            Item,
            _stock_sum.c.total_stock,
            ItemPhoto.item_id.label("photo_id"),
        )
        .outerjoin(_stock_sum, _stock_sum.c.item_id == Item.id)
        .outerjoin(ItemPhoto, ItemPhoto.item_id == Item.id)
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
        stmt = stmt.where(Item.min_stock > 0, _stock_sum.c.total_stock <= Item.min_stock)

    # count must drop the extra select column
    total = (
        db.scalar(
            select(func.count()).select_from(
                stmt.with_only_columns(Item.id).order_by(None).subquery()
            )
        )
        or 0
    )

    stmt = apply_sort(
        stmt,
        {
            "sku": Item.sku,
            "name": Item.name,
            "created_at": Item.created_at,
            "min_stock": Item.min_stock,
            "total_stock": _stock_sum.c.total_stock,
        },
        sort,
        "created_at",
    )
    stmt = apply_pagination(stmt, page)

    items = []
    for item, total_stock, photo_id in db.execute(stmt):
        out = sc.ItemOut.model_validate(item)
        out = out.model_copy(
            update={"total_stock": total_stock, "has_photo": photo_id is not None}
        )
        items.append(out)
    return sc.ItemList(items=items, page=page.page, page_size=page.page_size, total=total)


@router.post("", response_model=sc.ItemOut, status_code=201, dependencies=[_item_manage])
def create_item(
    payload: sc.ItemCreate,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("item:manage")),
):
    """FR-ITEM-01: create an item; SKU is unique."""
    item = master.create_item(db, request, actor, payload)
    return sc.ItemOut.model_validate(item)


@router.get("/{item_id}", response_model=sc.ItemDetail, dependencies=[_item_view])
def item_detail(item_id: int, db: DbSession):
    """FR-ITEM-03: item with per-warehouse stock and recent movements."""
    item = master.get_item_or_404(db, item_id)
    total_stock = db.scalar(
        select(func.coalesce(func.sum(StockLevel.quantity), 0)).where(StockLevel.item_id == item_id)
    )
    stock_rows = db.execute(
        select(StockLevel.warehouse_id, Warehouse.name, StockLevel.quantity)
        .join(Warehouse, Warehouse.id == StockLevel.warehouse_id)
        .where(StockLevel.item_id == item_id, StockLevel.quantity != 0)
        .order_by(Warehouse.name)
    ).all()
    movement_rows = db.execute(
        select(
            StockTransaction.id,
            StockTransaction.transaction_no,
            StockTransaction.type,
            StockTransaction.status,
            StockTransaction.transaction_date,
            StockTransactionLine.quantity,
            StockTransactionLine.balance_after,
            Warehouse.name,
        )
        .join(StockTransactionLine, StockTransactionLine.transaction_id == StockTransaction.id)
        .join(Warehouse, Warehouse.id == StockTransaction.warehouse_id)
        .where(StockTransactionLine.item_id == item_id)
        .order_by(StockTransaction.created_at.desc())
        .limit(10)
    ).all()
    base = sc.ItemOut.model_validate(item)
    base = base.model_copy(
        update={
            "total_stock": total_stock,
            "has_photo": db.get(ItemPhoto, item_id) is not None,
        }
    )
    detail = sc.ItemDetail.model_validate(
        base.model_dump()
        | {
            "stock_by_warehouse": [
                {"warehouse_id": w_id, "warehouse_name": wname, "quantity": qty}
                for w_id, wname, qty in stock_rows
            ],
            "recent_movements": [
                {
                    "transaction_id": t_id,
                    "transaction_no": tno,
                    "type": str(ttype),
                    "status": str(tstatus),
                    "transaction_date": tdate,
                    "quantity": qty,
                    "balance_after": bal,
                    "warehouse_name": wname,
                }
                for t_id, tno, ttype, tstatus, tdate, qty, bal, wname in movement_rows
            ],
        }
    )
    return detail


@router.patch("/{item_id}", response_model=sc.ItemOut, dependencies=[_item_manage])
def patch_item(
    item_id: int,
    payload: sc.ItemPatch,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("item:manage")),
):
    """FR-ITEM-04/05: update an item; the SKU locks after the first transaction."""
    item = master.update_item(db, request, actor, item_id, payload)
    total = db.scalar(
        select(func.coalesce(func.sum(StockLevel.quantity), 0)).where(StockLevel.item_id == item_id)
    )
    return sc.ItemOut.model_validate(item).model_copy(update={"total_stock": total})


@router.delete("/{item_id}", status_code=204, dependencies=[_item_manage])
def delete_item(
    item_id: int, request: Request, db: DbSession, actor=Depends(require_permission("item:manage"))
):
    """FR-ITEM-06: delete only while never transacted; otherwise deactivate."""
    master.delete_item(db, request, actor, item_id)


# --- item photos (post-v1) ---


@router.put("/{item_id}/photo", response_model=sc.ItemPhotoOut, dependencies=[_item_manage])
def put_item_photo(
    item_id: int,
    payload: sc.ItemPhotoIn,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("item:manage")),
):
    """Attach or replace the item's photo (base64 JSON body, <= 700 KB)."""
    return master.set_item_photo(db, request, actor, item_id, payload)


@router.get("/{item_id}/photo", dependencies=[_item_view])
def get_item_photo(item_id: int, db: DbSession):
    """Raw image bytes. The frontend fetches this with the API client (the
    access token lives in memory, so a plain <img src> cannot authenticate)."""
    row = master.get_item_photo(db, item_id)
    etag = f'"{hashlib.sha1(row.content).hexdigest()[:16]}"'
    return Response(
        content=row.content,
        media_type=row.content_type,
        headers={"ETag": etag, "Cache-Control": "private, max-age=86400"},
    )


@router.delete("/{item_id}/photo", status_code=204, dependencies=[_item_manage])
def delete_item_photo(
    item_id: int, request: Request, db: DbSession, actor=Depends(require_permission("item:manage"))
):
    """Remove the item's photo."""
    master.delete_item_photo(db, request, actor, item_id)
