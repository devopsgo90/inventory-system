"""Shared pytest fixtures.

Tests use a real PostgreSQL database (per REQUIREMENTS §9: locking and
constraints must be tested on the real engine). Provide TEST_DATABASE_URL;
if absent, DB-backed tests are skipped so unit tests still run anywhere.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from urllib.parse import quote, urlparse, urlunparse

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

# Deterministic, safe test configuration (never used in production).
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("JWT_SECRET", "test-" + "x" * 40)
os.environ.setdefault("POSTGRES_PASSWORD", "test-password")
os.environ.setdefault("BOOTSTRAP_ADMIN_USERNAME", "admin")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test-admin-password-123")

TEST_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://inventory:***@127.0.0.1:5432/inventory_test",
)


def _admin_url() -> str:
    """Same server but the maintenance database, for CREATE DATABASE."""
    url = make_url(TEST_URL)
    return url.set(database="postgres").render_as_string(hide_password=False)


def _ensure_test_database() -> bool:
    try:
        eng = create_engine(_admin_url(), isolation_level="AUTOCOMMIT")
        with eng.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :db"),
                {"db": make_url(TEST_URL).database},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{make_url(TEST_URL).database}"'))
        eng.dispose()
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    if not _ensure_test_database():
        pytest.skip("PostgreSQL test database not reachable via TEST_DATABASE_URL")
    eng = create_engine(TEST_URL)
    # Fresh schema for the session, driven by Alembic migrations.
    _run_migrations(eng, "head")
    yield eng
    _run_migrations(eng, "base")
    eng.dispose()


def _run_migrations(eng: Engine, revision: str) -> None:
    from alembic import command
    from alembic.config import Config

    here = os.path.dirname(os.path.dirname(__file__))  # backend/
    cfg = Config(os.path.join(here, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "alembic"))
    os.environ["TEST_DATABASE_URL"] = TEST_URL
    from app.core.config import get_settings

    get_settings.cache_clear()
    if revision == "head":
        with eng.begin() as conn:  # ensure extensions-capable role
            conn.execute(text("SELECT 1"))
        command.upgrade(cfg, "head")
    else:
        command.downgrade(cfg, "base")


@pytest.fixture()
def session(engine: Engine) -> Iterator[Session]:
    """Session rolled back after each test; outer transaction keeps data isolated."""
    connection = engine.connect()
    trans = connection.begin()
    TestingSession = sessionmaker(bind=connection, expire_on_commit=False)
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()
        trans.rollback()
        connection.close()
