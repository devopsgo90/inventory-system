"""Master-data business logic: categories, warehouses, items (T-301..T-305).

Delete rules follow REQUIREMENTS §2: categories die only when unreferenced,
warehouses only without transactions and without stock, items only without
transactions; a SKU locks once the item has transaction lines (FR-ITEM-06).
"""

from __future__ import annotations

import base64
import binascii
from typing import Any

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, NotFound
from app.models.item import Category, Item, ItemPhoto, Warehouse
from app.models.stock import StockLevel, StockTransaction, StockTransactionLine
from app.schemas.master import (
    MAX_PHOTO_BYTES,
    CategoryCreate,
    CategoryPatch,
    ItemCreate,
    ItemPatch,
    ItemPhotoIn,
    ItemPhotoOut,
    WarehouseCreate,
    WarehousePatch,
)
from app.services import audit


def field_diff(instance: Any, updates: dict) -> dict:
    """{field: {old,new}} for changed fields only (stringified for JSONB)."""
    changes: dict = {}
    for field, new in updates.items():
        old = getattr(instance, field)
        if old != new:
            changes[field] = {"old": str(old), "new": str(new)}
    return changes


def _conflict_on_flush(db: Session, message: str) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict(message) from exc


# --- categories ---


def get_category_or_404(db: Session, cat_id: int) -> Category:
    obj = db.get(Category, cat_id)
    if obj is None:
        raise NotFound("Category not found")
    return obj


def create_category(db: Session, request: Request, actor, data: CategoryCreate) -> Category:
    obj = Category(**data.model_dump())
    db.add(obj)
    _conflict_on_flush(db, "Category code or name is already taken")
    audit.record(
        db,
        action="category_create",
        user_id=actor.id,
        entity_type="category",
        entity_id=obj.id,
        changes={"code": obj.code, "name": obj.name},
        request=request,
    )
    return obj


def update_category(
    db: Session, request: Request, actor, cat_id: int, data: CategoryPatch
) -> Category:
    obj = get_category_or_404(db, cat_id)
    changes = field_diff(obj, data.model_dump(exclude_unset=True))
    for field, new in {**data.model_dump(exclude_unset=True)}.items():
        setattr(obj, field, new)
    if changes:
        audit.record(
            db,
            action="category_update",
            user_id=actor.id,
            entity_type="category",
            entity_id=obj.id,
            changes=changes,
            request=request,
        )
    return obj


def delete_category(db: Session, request: Request, actor, cat_id: int) -> None:
    obj = get_category_or_404(db, cat_id)
    used = db.scalar(select(func.count()).select_from(Item).where(Item.category_id == cat_id))
    if used:
        raise Conflict(f"Category is used by {used} item(s)")
    db.delete(obj)
    audit.record(
        db,
        action="category_delete",
        user_id=actor.id,
        entity_type="category",
        entity_id=cat_id,
        changes={"code": obj.code, "name": obj.name},
        request=request,
    )


# --- warehouses ---


def get_warehouse_or_404(db: Session, wh_id: int) -> Warehouse:
    obj = db.get(Warehouse, wh_id)
    if obj is None:
        raise NotFound("Warehouse not found")
    return obj


def create_warehouse(db: Session, request: Request, actor, data: WarehouseCreate) -> Warehouse:
    obj = Warehouse(**data.model_dump())
    db.add(obj)
    _conflict_on_flush(db, "Warehouse code or name is already taken")
    audit.record(
        db,
        action="warehouse_create",
        user_id=actor.id,
        entity_type="warehouse",
        entity_id=obj.id,
        changes={"code": obj.code, "name": obj.name},
        request=request,
    )
    return obj


def update_warehouse(
    db: Session, request: Request, actor, wh_id: int, data: WarehousePatch
) -> Warehouse:
    obj = get_warehouse_or_404(db, wh_id)
    fields = data.model_dump(exclude_unset=True)
    changes = field_diff(obj, fields)
    for field, new in fields.items():
        setattr(obj, field, new)
    if changes:
        audit.record(
            db,
            action="warehouse_update",
            user_id=actor.id,
            entity_type="warehouse",
            entity_id=obj.id,
            changes=changes,
            request=request,
        )
    return obj


def delete_warehouse(db: Session, request: Request, actor, wh_id: int) -> None:
    obj = get_warehouse_or_404(db, wh_id)
    trx = db.scalar(
        select(func.count())
        .select_from(StockTransaction)
        .where(StockTransaction.warehouse_id == wh_id)
    )
    if trx:
        raise Conflict(f"Warehouse has {trx} transaction(s)")
    with_stock = db.scalar(
        select(func.count())
        .select_from(StockLevel)
        .where(StockLevel.warehouse_id == wh_id, StockLevel.quantity != 0)
    )
    if with_stock:
        raise Conflict(f"Warehouse still holds stock in {with_stock} item(s)")
    db.delete(obj)
    audit.record(
        db,
        action="warehouse_delete",
        user_id=actor.id,
        entity_type="warehouse",
        entity_id=wh_id,
        changes={"code": obj.code, "name": obj.name},
        request=request,
    )


# --- items ---


def get_item_or_404(db: Session, item_id: int) -> Item:
    obj = db.get(Item, item_id)
    if obj is None:
        raise NotFound("Item not found")
    return obj


def _require_active_category(db: Session, category_id: int) -> None:
    cat = db.get(Category, category_id)
    if cat is None:
        raise BadRequest("category_id does not exist")
    if not cat.is_active:
        raise BadRequest("Category is inactive and cannot be chosen")


def _item_has_lines(db: Session, item_id: int) -> bool:
    return bool(
        db.scalar(
            select(func.count())
            .select_from(StockTransactionLine)
            .where(StockTransactionLine.item_id == item_id)
        )
    )


def create_item(db: Session, request: Request, actor, data: ItemCreate) -> Item:
    _require_active_category(db, data.category_id)
    obj = Item(**data.model_dump(), created_by=actor.id)
    db.add(obj)
    _conflict_on_flush(db, "SKU or barcode is already taken")
    audit.record(
        db,
        action="item_create",
        user_id=actor.id,
        entity_type="item",
        entity_id=obj.id,
        changes={"sku": obj.sku, "name": obj.name},
        request=request,
    )
    return obj


def update_item(db: Session, request: Request, actor, item_id: int, data: ItemPatch) -> Item:
    obj = get_item_or_404(db, item_id)
    fields = data.model_dump(exclude_unset=True)
    if "sku" in fields and fields["sku"] != obj.sku and _item_has_lines(db, item_id):
        raise BadRequest("SKU cannot be changed after the item has transactions")
    if "category_id" in fields:
        _require_active_category(db, fields["category_id"])
    changes = field_diff(obj, fields)
    for field, new in fields.items():
        setattr(obj, field, new)
    _conflict_on_flush(db, "SKU or barcode is already taken")
    if changes:
        audit.record(
            db,
            action="item_update",
            user_id=actor.id,
            entity_type="item",
            entity_id=obj.id,
            changes=changes,
            request=request,
        )
    return obj


def delete_item(db: Session, request: Request, actor, item_id: int) -> None:
    obj = get_item_or_404(db, item_id)
    if _item_has_lines(db, item_id):
        raise Conflict("Item has transactions and cannot be deleted")
    # zero balances may linger as rows; they go with the item
    balances = db.scalars(select(StockLevel).where(StockLevel.item_id == item_id)).all()
    for row in balances:
        if row.quantity != 0:
            raise Conflict("Item still has stock and cannot be deleted")
        db.delete(row)
    db.delete(obj)
    audit.record(
        db,
        action="item_delete",
        user_id=actor.id,
        entity_type="item",
        entity_id=item_id,
        changes={"sku": obj.sku},
        request=request,
    )


# --- item photos (post-v1) ---


def _sniff_image(content: bytes) -> str | None:
    """Magic-byte check: returns the real MIME type or None."""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"GIF87a") or content.startswith(b"GIF89a"):
        return "image/gif"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def set_item_photo(
    db: Session, request: Request, actor, item_id: int, data: ItemPhotoIn
) -> ItemPhotoOut:
    obj = get_item_or_404(db, item_id)
    try:
        raw = base64.b64decode(data.data, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BadRequest("photo data is not valid base64") from exc
    if not raw:
        raise BadRequest("photo is empty")
    if len(raw) > MAX_PHOTO_BYTES:
        raise BadRequest(
            f"photo exceeds {MAX_PHOTO_BYTES // 1000} KB; pick a smaller image or crop it first"
        )
    sniffed = _sniff_image(raw)
    if sniffed is None:
        raise BadRequest("only JPEG, PNG, WebP and GIF images are supported")
    if sniffed != data.content_type:
        raise BadRequest("content_type does not match the actual image data")

    row = db.get(ItemPhoto, obj.id)
    if row is None:
        row = ItemPhoto(item_id=obj.id)
        db.add(row)
    row.content = raw
    row.content_type = sniffed
    db.flush()
    db.refresh(row)
    audit.record(
        db,
        action="item_photo_update",
        user_id=actor.id,
        entity_type="item",
        entity_id=obj.id,
        changes={"size": len(raw), "content_type": sniffed},
        request=request,
    )
    return ItemPhotoOut(content_type=sniffed, size=len(raw), updated_at=row.updated_at)


def get_item_photo(db: Session, item_id: int) -> ItemPhoto:
    get_item_or_404(db, item_id)
    row = db.get(ItemPhoto, item_id)
    if row is None:
        raise NotFound("item has no photo")
    return row


def delete_item_photo(db: Session, request: Request, actor, item_id: int) -> None:
    row = db.get(ItemPhoto, item_id)
    if row is None:
        raise NotFound("item has no photo")
    db.delete(row)
    db.flush()
    audit.record(
        db,
        action="item_photo_delete",
        user_id=actor.id,
        entity_type="item",
        entity_id=item_id,
        changes={},
        request=request,
    )
