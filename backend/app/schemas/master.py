"""Input/output models for categories, warehouses, items (Phase 3).

Quantities are serialised as strings per §6.1; inputs accept both.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.schemas.auth_users_roles import _StrictIn  # reuse extra=forbid base


def _q_str(v: Decimal | float | None) -> str | None:
    return None if v is None else format(Decimal(str(v)), "f")


def _q_req(v: Decimal | float) -> str:
    return format(Decimal(str(v)), "f")


# --- categories ---


class CategoryCreate(_StrictIn):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class CategoryPatch(_StrictIn):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: str | None
    is_active: bool


class CategoryList(BaseModel):
    items: list[CategoryOut]
    page: int
    page_size: int
    total: int


# --- warehouses ---


class WarehouseCreate(_StrictIn):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    name: str = Field(min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=500)


class WarehousePatch(_StrictIn):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class WarehouseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    address: str | None
    is_active: bool


class WarehouseList(BaseModel):
    items: list[WarehouseOut]
    page: int
    page_size: int
    total: int


# --- items ---


class ItemCreate(_StrictIn):
    sku: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
    barcode: str | None = Field(default=None, min_length=3, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    category_id: int
    unit: str = Field(min_length=1, max_length=20)
    min_stock: Decimal = Field(default=Decimal("0"), ge=0, le=Decimal("999999999"))


class ItemPatch(_StrictIn):
    sku: str | None = Field(
        default=None, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$"
    )
    barcode: str | None = Field(default=None, min_length=3, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    category_id: int | None = None
    unit: str | None = Field(default=None, min_length=1, max_length=20)
    min_stock: Decimal | None = Field(default=None, ge=0, le=Decimal("999999999"))
    is_active: bool | None = None


class CategoryBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    barcode: str | None
    name: str
    description: str | None
    category: CategoryBrief
    unit: str
    min_stock: Decimal
    is_active: bool
    total_stock: Decimal | None = None
    has_photo: bool = False

    @field_serializer("min_stock", "total_stock", when_used="json")
    def _ser_q(self, v: Decimal | float | None) -> str | None:
        return _q_str(v)


class ItemList(BaseModel):
    items: list[ItemOut]
    page: int
    page_size: int
    total: int


class WarehouseStock(BaseModel):
    warehouse_id: int
    warehouse_name: str
    quantity: Decimal

    @field_serializer("quantity", when_used="json")
    def _ser_q(self, v: Decimal) -> str:
        return _q_req(v)


class MovementOut(BaseModel):
    transaction_id: int
    transaction_no: str
    type: str
    status: str
    transaction_date: date
    quantity: Decimal
    balance_after: Decimal
    warehouse_name: str

    @field_serializer("quantity", "balance_after", when_used="json")
    def _ser_q(self, v: Decimal) -> str:
        return _q_req(v)


class ItemDetail(ItemOut):
    stock_by_warehouse: list[WarehouseStock]
    recent_movements: list[MovementOut]


# --- item photos (post-v1) ---

MAX_PHOTO_BYTES = 700_000  # decoded bytes; the frontend downscales before upload
PHOTO_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")


class ItemPhotoIn(_StrictIn):
    """Base64 image (data-url prefix stripped client-side)."""

    data: str = Field(min_length=1, max_length=1_400_000)
    content_type: str = Field(min_length=8, max_length=20)


class ItemPhotoOut(BaseModel):
    content_type: str
    size: int
    updated_at: datetime
