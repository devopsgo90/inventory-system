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
