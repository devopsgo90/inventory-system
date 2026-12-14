"""Reference-data seed behaviour (T-109)."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import DEFAULT_ROLES, PERMISSIONS
from app.models.user import Permission, Role, RolePermission, User
from app.seed import seed_reference_data

pytestmark = pytest.mark.integration


def test_first_seed_creates_catalog(session: Session, monkeypatch) -> None:
    # Isolate from committed data other tests may have seeded: purge the
    # catalog (and any rows referencing it) inside this transaction,
    # rolled back at teardown, so "first run" counts hold in any order.
    from app.models.item import Category, Item, Warehouse
    from app.models.stock import (
        StockLevel,
        StockTransaction,
        StockTransactionLine,
    )

    for model in (
        StockTransactionLine,
        StockTransaction,
        StockLevel,
        Item,
        User,
        Warehouse,
        Category,
        RolePermission,
        Permission,
        Role,
    ):
        session.query(model).delete()
    session.flush()
    counts = seed_reference_data(session)
    assert counts["permissions_created"] == len(PERMISSIONS)
    assert counts["roles_created"] == len(DEFAULT_ROLES)
    perms = set(session.scalars(select(Permission.code)))
    assert perms == set(PERMISSIONS)
    admin = session.scalar(select(User).where(User.username == "admin"))
    assert admin is not None
    assert admin.must_change_password is True


def test_seed_is_idempotent(session: Session) -> None:
    seed_reference_data(session)
    counts = seed_reference_data(session)
    assert counts["permissions_created"] == 0
    assert counts["roles_created"] == 0
    assert counts["users_created"] == 0
    roles = list(session.scalars(select(Role)))
    assert {r.name for r in roles} == set(DEFAULT_ROLES)


def test_role_matrix_matches_requirements(session: Session) -> None:
    seed_reference_data(session)
    staff = session.scalar(select(Role).where(Role.name == "Staff"))
    codes = {p.code for p in staff.permissions}
    assert "stock_out:create" in codes
    assert "item:manage" not in codes
    assert "user:manage" not in codes
    admin = session.scalar(select(Role).where(Role.name == "Admin"))
    assert {p.code for p in admin.permissions} == set(PERMISSIONS)
