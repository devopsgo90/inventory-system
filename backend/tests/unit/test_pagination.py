from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.pagination import (
    MAX_PAGE_SIZE,
    PageParams,
    apply_pagination,
    apply_sort,
    paged_payload,
)
from app.models.user import User


def test_page_size_is_capped() -> None:
    assert PageParams(page=1, page_size=999).page_size == MAX_PAGE_SIZE


def test_page_minimum_is_one() -> None:
    assert PageParams(page=0, page_size=10).page == 1


def test_apply_pagination_offsets() -> None:
    stmt = apply_pagination(select(User.id), PageParams(page=3, page_size=10))
    compiled = str(stmt.compile())
    assert "LIMIT" in compiled and "OFFSET" in compiled


def test_unknown_sort_falls_back_to_default() -> None:
    stmt = apply_sort(select(User.id), {"username": User.username}, "-bogus", "username")
    sql = str(stmt.compile())
    assert "ORDER BY users.username" in sql


def test_desc_sort_applies() -> None:
    stmt = apply_sort(select(User.id), {"id": User.id}, "-id", "id")
    assert "DESC" in str(stmt.compile())


def test_paged_payload_shape() -> None:
    payload = paged_payload([1, 2], PageParams(page=1, page_size=2), total=9)
    assert payload == {"items": [1, 2], "page": 1, "page_size": 2, "total": 9}
