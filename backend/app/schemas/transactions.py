"""Input/output models for the stock engine (Phase 4).

Quantities serialise as fixed-point strings (§6.1); inputs accept str/Decimal.
"""

from __future__ import annotations

import collections.abc
import types
import typing
from datetime import date, datetime
from decimal import Decimal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    GetJsonSchemaHandler,
    field_serializer,
    field_validator,
    model_validator,
)
from pydantic.fields import FieldInfo
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import core_schema

from app.schemas.auth_users_roles import _StrictIn


def _q(v: Decimal | float | None) -> str | None:
    return None if v is None else format(Decimal(str(v)), "f")


def _ann_json_type(ann: object) -> dict[str, object] | None:
    """JSON schema fragment for an annotation we serialise verbatim."""
    if ann is Decimal:
        return {"type": "string"}  # _Ser emits fixed-point strings
    if ann is int:
        return {"type": "integer"}
    if ann is str:
        return {"type": "string"}
    if ann is bool:
        return {"type": "boolean"}
    if ann is date:
        return {"type": "string", "format": "date"}
    if ann is datetime:
        return {"type": "string", "format": "date-time"}
    origin = typing.get_origin(ann)
    if origin in (typing.Union, types.UnionType):
        args = typing.get_args(ann)
        real = [a for a in args if a is not type(None)]
        if len(real) == 1:
            inner = _ann_json_type(real[0])
            if inner is None:
                return None
            if len(real) != len(args):  # Optional[X]
                return {"anyOf": [inner, {"type": "null"}]}
            return inner
        return None
    if origin in (list, collections.abc.Sequence):
        args = typing.get_args(ann)
        if args and isinstance(args[0], type) and issubclass(args[0], BaseModel):
            return {
                "type": "array",
                "items": {"$ref": f"#/components/schemas/{args[0].__name__}"},
            }
        inner = _ann_json_type(args[0]) if args else None
        return None if inner is None else {"type": "array", "items": inner}
    if origin is dict:
        return {"type": "object"}
    if isinstance(ann, type) and issubclass(ann, BaseModel):
        return {"$ref": f"#/components/schemas/{ann.__name__}"}
    # Anything else: keep pydantic's own resolution untouched.
    return None


class _Ser(BaseModel):
    """Serialise every Decimal field to its fixed-point string form (§6.1).

    The ``*`` field serializer erases pydantic's per-field JSON schema
    types (everything collapses to ``{title}`` with no ``type``), which
    would make the generated TypeScript ``unknown``. ``__get_pydantic_json_schema__``
    restores them from the annotations so the OpenAPI contract stays exact.
    """

    @field_serializer("*", when_used="json", check_fields=False)
    def _ser_dec(self, v: object) -> object:
        if isinstance(v, Decimal):
            return _q(v)  # type: ignore[arg-type]
        return v

    @classmethod
    def __get_pydantic_json_schema__(
        cls, schema: core_schema.CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        js: JsonSchemaValue = handler(schema)  # type: ignore[no-any-return, call-overload]
        props = js.get("properties")
        if not isinstance(props, dict):
            return js
        for name, finfo in cls.model_fields.items():
            prop = props.get(name)
            if not isinstance(prop, dict):
                continue
            if "type" in prop or "anyOf" in prop or "$ref" in prop:
                continue
            ann = finfo.annotation
            frag = _ann_json_type(ann)
            if frag is not None and isinstance(finfo, FieldInfo):
                title = finfo.title or prop.get("title")
                if title:
                    frag = {**frag, "title": str(title)}
                props[name] = frag
        return js


class LineIn(_StrictIn):
    item_id: int
    quantity: Decimal = Field(gt=0, le=Decimal("999999999"))
    notes: str | None = Field(default=None, max_length=255)

    @field_validator("quantity")
    @classmethod
    def _at_most_three_decimals(cls, v: Decimal) -> Decimal:
        # Quantities are stored as Numeric(14,3). Accepting finer input would
        # either silently round (line vs ledger drift) or - when rounding to
        # zero - violate CHECK(quantity > 0) with a 500. Reject explicitly.
        if v != v.quantize(Decimal("0.001")):
            raise ValueError("quantity supports at most 3 decimal places")
        return v


class TransactionPost(_StrictIn):
    warehouse_id: int
    transaction_date: date
    reference_no: str | None = Field(default=None, max_length=64)
    counterparty: str | None = Field(default=None, max_length=150)
    notes: str | None = Field(default=None, max_length=2000)
    lines: list[LineIn] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _no_duplicate_items(self) -> TransactionPost:
        ids = [ln.item_id for ln in self.lines]  # FR-TRX-05
        if len(ids) != len(set(ids)):
            raise ValueError("An item may appear only once per transaction")
        return self


class VoidRequest(_StrictIn):
    reason: str = Field(min_length=3, max_length=2000)  # FR-TRX-08


class LineOut(_Ser):
    model_config = ConfigDict(from_attributes=True)

    line_no: int
    item_id: int
    sku: str
    item_name: str
    unit: str
    quantity: Decimal
    balance_after: Decimal
    notes: str | None


class TransactionOut(_Ser):
    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_no: str
    type: str
    status: str
    warehouse_id: int
    warehouse_name: str
    transaction_date: date
    reference_no: str | None
    counterparty: str | None
    notes: str | None
    idempotency_key: str | None = None
    created_by: int
    created_at: datetime
    voided_by: int | None = None
    voided_at: datetime | None = None
    void_reason: str | None = None
    lines: list[LineOut] = []


class TransactionList(BaseModel):
    items: list[TransactionOut]
    page: int
    page_size: int
    total: int


class StockRow(_Ser):
    model_config = ConfigDict(from_attributes=True)

    item_id: int
    sku: str
    item_name: str
    unit: str
    warehouse_id: int
    warehouse_name: str
    quantity: Decimal
    min_stock: Decimal


class StockList(BaseModel):
    items: list[StockRow]
    page: int
    page_size: int
    total: int


class AvailabilityOut(_Ser):
    item_id: int
    warehouse_id: int
    quantity: Decimal
    unit: str


class LowStockRow(_Ser):
    item_id: int
    sku: str
    item_name: str
    unit: str
    category_name: str
    min_stock: Decimal
    total_stock: Decimal
    shortage: Decimal


class LowStockList(BaseModel):
    items: list[LowStockRow]
    page: int
    page_size: int
    total: int


class LowStockCount(BaseModel):
    low: int
    out_of_stock: int


class StockCardRow(_Ser):
    transaction_id: int
    transaction_no: str
    type: str
    status: str
    effective_date: date
    quantity: Decimal
    balance: Decimal
    warehouse_id: int
    warehouse_name: str
    reference_no: str | None
    counterparty: str | None
    voided_at: datetime | None
    notes: str | None


class StockCardOut(_Ser):
    item_id: int
    sku: str
    balance: Decimal
    movements: list[StockCardRow]
