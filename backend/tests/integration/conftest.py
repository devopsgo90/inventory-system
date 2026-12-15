"""Shared integration fixtures for API tests.

The request session of the running app commits (unlike the rolled-back
``session`` fixture), so data created through the API persists for the
test session — usernames are therefore unique per test.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.passwords import hash_password
from app.db.session import session_scope
from app.main import create_app
from app.models.user import Role, User
from app.seed import seed_reference_data

STRONG_PW = "Tr0ub4dor&3-x"  # policy-passing test password (not a real secret)


@pytest.fixture()
def client() -> Iterator[TestClient]:
    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def seeded(engine) -> str:
    """Reference data (permissions, roles) idempotently present."""
    db = session_scope()
    try:
        seed_reference_data(db)
        db.commit()
    finally:
        db.close()
    return "seeded"


def fresh_user(
    db: Session,
    role: Role,
    *,
    password: str = STRONG_PW,
    must_change: bool = False,
    active: bool = True,
    username: str | None = None,
) -> User:
    user = User(
        username=username or f"u{uuid.uuid4().hex[:12]}",
        full_name="Test Subject",
        password_hash=hash_password(password),
        role_id=role.id,
        is_active=active,
        must_change_password=must_change,
    )
    db.add(user)
    db.commit()  # the app uses its own session; setup data must be visible now
    return user


@pytest.fixture()
def db() -> Iterator[Session]:
    session = session_scope()
    try:
        yield session
        session.commit()
    finally:
        session.close()


@pytest.fixture()
def roles(db: Session, seeded: str) -> dict[str, Role]:
    return {r.name: r for r in db.query(Role).all()}


def login(client: TestClient, username: str, password: str = STRONG_PW):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def auth_header(client: TestClient, username: str, password: str = STRONG_PW) -> dict:
    res = login(client, username, password)
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture()
def scope(db: Session):
    """Phase 5 tests purge everything they registered at teardown.

    Older suites assert on global first-page/catalogue contents of the shared
    integration DB; keeping this data around would make results order-dependent.
    """
    created: dict[str, list[int]] = {
        "categories": [],
        "warehouses": [],
        "items": [],
        "users": [],
        "roles": [],
    }
    yield created

    from sqlalchemy import or_, select

    from app.models.item import Category, Item
    from app.models.stock import StockLevel, StockTransaction, StockTransactionLine
    from app.models.user import RefreshToken, Role, User

    whs = created["warehouses"]
    items = created["items"]
    conds = []
    if whs:
        conds.append(StockTransaction.warehouse_id.in_(whs))
    if items:
        conds.append(
            StockTransaction.id.in_(
                select(StockTransactionLine.transaction_id).where(
                    StockTransactionLine.item_id.in_(items)
                )
            )
        )
    if conds:
        tids = [int(t) for t in db.scalars(select(StockTransaction.id).where(or_(*conds)))]
        if tids:
            db.query(StockTransactionLine).filter(
                StockTransactionLine.transaction_id.in_(tids)
            ).delete(synchronize_session=False)
            db.query(StockTransaction).filter(StockTransaction.id.in_(tids)).delete(
                synchronize_session=False
            )
        level_conds = []
        if items:
            level_conds.append(StockLevel.item_id.in_(items))
        if whs:
            level_conds.append(StockLevel.warehouse_id.in_(whs))
        db.query(StockLevel).filter(or_(*level_conds)).delete(synchronize_session=False)
    if items:
        db.query(Item).filter(Item.id.in_(items)).delete(synchronize_session=False)
    if created["users"]:
        db.query(RefreshToken).filter(RefreshToken.user_id.in_(created["users"])).delete(
            synchronize_session=False
        )
        db.query(User).filter(User.id.in_(created["users"])).delete(synchronize_session=False)
    if created["roles"]:
        db.query(Role).filter(Role.id.in_(created["roles"])).delete(synchronize_session=False)
    if created["categories"]:
        db.query(Category).filter(Category.id.in_(created["categories"])).delete(
            synchronize_session=False
        )
    db.commit()
