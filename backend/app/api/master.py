"""Categories & warehouses API (T-301, T-302).

The two resources share shape; the list query helper is generic, the
routers are explicit.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.sql import Select

from app.core.pagination import PageParams, apply_pagination, apply_sort
from app.deps import DbSession, require_permission
from app.models.item import Category, Warehouse
from app.schemas import master as sc
from app.services import master


def _paged_list(
    db: DbSession,
    stmt: Select,
    sortable: dict,
    page: PageParams,
    sort: str | None,
    default_sort: str,
):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    stmt = apply_sort(stmt, sortable, sort, default_sort)
    stmt = apply_pagination(stmt, page)
    return db.scalars(stmt).all(), total


# --- categories ---

categories_router = APIRouter(prefix="/categories", tags=["categories"])

_cat_view = Depends(require_permission("category:view"))
_cat_manage = Depends(require_permission("category:manage"))


@categories_router.get("", response_model=sc.CategoryList, dependencies=[_cat_view])
def list_categories(
    db: DbSession,
    page: Annotated[PageParams, Depends()],
    sort: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    active: bool | None = Query(default=None),
):
    """FR-CAT-01: paged category list."""
    stmt = select(Category)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(or_(Category.code.ilike(like), Category.name.ilike(like)))
    if active is not None:
        stmt = stmt.where(Category.is_active.is_(active))
    items, total = _paged_list(
        db,
        stmt,
        {
            "name": Category.name,
            "code": Category.code,
            "created_at": Category.created_at,
        },
        page,
        sort,
        "name",
    )
    return sc.CategoryList(
        items=[sc.CategoryOut.model_validate(c) for c in items],
        page=page.page,
        page_size=page.page_size,
        total=total,
    )


@categories_router.post(
    "", response_model=sc.CategoryOut, status_code=201, dependencies=[_cat_manage]
)
def create_category(
    payload: sc.CategoryCreate,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("category:manage")),
):
    """FR-CAT-02: create a category (code and name are unique)."""
    return sc.CategoryOut.model_validate(master.create_category(db, request, actor, payload))


@categories_router.get("/{obj_id}", response_model=sc.CategoryOut, dependencies=[_cat_view])
def category_detail(obj_id: int, db: DbSession):
    """FR-CAT-01: category detail."""
    return sc.CategoryOut.model_validate(master.get_category_or_404(db, obj_id))


@categories_router.patch("/{obj_id}", response_model=sc.CategoryOut, dependencies=[_cat_manage])
def patch_category(
    obj_id: int,
    payload: sc.CategoryPatch,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("category:manage")),
):
    """FR-CAT-03: rename, describe, or re-activate a category."""
    return sc.CategoryOut.model_validate(
        master.update_category(db, request, actor, obj_id, payload)
    )


@categories_router.delete("/{obj_id}", status_code=204, dependencies=[_cat_manage])
def delete_category(
    obj_id: int,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("category:manage")),
):
    """FR-CAT-03: delete only while never referenced; otherwise deactivate."""
    master.delete_category(db, request, actor, obj_id)


# --- warehouses ---

warehouses_router = APIRouter(prefix="/warehouses", tags=["warehouses"])

_wh_view = Depends(require_permission("warehouse:view"))
_wh_manage = Depends(require_permission("warehouse:manage"))


@warehouses_router.get("", response_model=sc.WarehouseList, dependencies=[_wh_view])
def list_warehouses(
    db: DbSession,
    page: Annotated[PageParams, Depends()],
    sort: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    active: bool | None = Query(default=None),
):
    """FR-WH-01: paged warehouse list."""
    stmt = select(Warehouse)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(or_(Warehouse.code.ilike(like), Warehouse.name.ilike(like)))
    if active is not None:
        stmt = stmt.where(Warehouse.is_active.is_(active))
    items, total = _paged_list(
        db,
        stmt,
        {
            "name": Warehouse.name,
            "code": Warehouse.code,
            "created_at": Warehouse.created_at,
        },
        page,
        sort,
        "name",
    )
    return sc.WarehouseList(
        items=[sc.WarehouseOut.model_validate(w) for w in items],
        page=page.page,
        page_size=page.page_size,
        total=total,
    )


@warehouses_router.post(
    "", response_model=sc.WarehouseOut, status_code=201, dependencies=[_wh_manage]
)
def create_warehouse(
    payload: sc.WarehouseCreate,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("warehouse:manage")),
):
    """FR-WH-02: create a warehouse (code and name are unique)."""
    return sc.WarehouseOut.model_validate(master.create_warehouse(db, request, actor, payload))


@warehouses_router.get("/{obj_id}", response_model=sc.WarehouseOut, dependencies=[_wh_view])
def warehouse_detail(obj_id: int, db: DbSession):
    """FR-WH-01: warehouse detail."""
    return sc.WarehouseOut.model_validate(master.get_warehouse_or_404(db, obj_id))


@warehouses_router.patch("/{obj_id}", response_model=sc.WarehouseOut, dependencies=[_wh_manage])
def patch_warehouse(
    obj_id: int,
    payload: sc.WarehousePatch,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("warehouse:manage")),
):
    """FR-WH-03: rename, describe, or re-activate a warehouse."""
    return sc.WarehouseOut.model_validate(
        master.update_warehouse(db, request, actor, obj_id, payload)
    )


@warehouses_router.delete("/{obj_id}", status_code=204, dependencies=[_wh_manage])
def delete_warehouse(
    obj_id: int,
    request: Request,
    db: DbSession,
    actor=Depends(require_permission("warehouse:manage")),
):
    """FR-WH-03: delete only while never referenced; otherwise deactivate."""
    master.delete_warehouse(db, request, actor, obj_id)
