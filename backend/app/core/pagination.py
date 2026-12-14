"""Pagination, sorting and filter helpers (T-112).

Sort fields are checked against an explicit allow-list per endpoint to
prevent ORDER BY injection; direction suffix '-' means DESC.
"""

from __future__ import annotations

from typing import Any

from fastapi import Query
from pydantic import BaseModel, field_validator
from sqlalchemy import asc, desc
from sqlalchemy.sql import Select

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 25


class PageParams(BaseModel):
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE

    @field_validator("page")
    @classmethod
    def _page_min(cls, v: int) -> int:
        return max(v, 1)

    @field_validator("page_size")
    @classmethod
    def _size_cap(cls, v: int) -> int:
        return min(max(v, 1), MAX_PAGE_SIZE)


def page_params(
    page: int = Query(1, ge=1),
    page_size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
) -> PageParams:
    """FastAPI dependency for pagination query params."""
    return PageParams(page=page, page_size=page_size)


def apply_sort(stmt: Select, allowed: dict[str, Any], sort: str | None, default: str) -> Select:
    """Apply `-field`/`field` sorting; unknown or empty falls back to default.

    `allowed` maps sort keys to columns or column expressions.
    """
    key = sort or default
    descending = key.startswith("-")
    name = key[1:] if descending else key
    column = allowed.get(name)
    if column is None:
        name = default.lstrip("-")
        descending = default.startswith("-")
        column = allowed[name]
    return stmt.order_by(desc(column) if descending else asc(column))


def apply_pagination(stmt: Select, params: PageParams) -> Select:
    return stmt.limit(params.page_size).offset((params.page - 1) * params.page_size)


def paged_payload(items: list, page: PageParams, total: int) -> dict:
    return {
        "items": items,
        "page": page.page,
        "page_size": page.page_size,
        "total": total,
    }
