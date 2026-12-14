"""T-108: the application role is really restricted (verified via DB).

Connects with the app-role credentials from the environment (APP_DB_USER /
APP_DB_PASSWORD) and asserts the grant matrix of REQUIREMENTS 5.3. Uses
WHERE FALSE so privilege checks are exercised without touching rows.
"""

from __future__ import annotations

from collections.abc import Iterator

import psycopg
import pytest
from sqlalchemy.engine import make_url

from app.core.config import get_settings


@pytest.fixture()
def app_conn(request) -> Iterator[psycopg.Connection]:
    """Connection as the restricted role; engine fixture ran the migrations."""
    settings = get_settings()
    if not settings.app_db_password:
        pytest.skip("APP_DB_PASSWORD not set in environment")
    if "engine" not in request.fixturenames:
        request.getfixturevalue("engine")  # ensure schema + grants exist
    owner_url = make_url(settings.test_database_url or settings.migration_database_url)
    conn = psycopg.connect(
        host=owner_url.host,
        port=owner_url.port or 5432,
        dbname=owner_url.database,
        user=settings.app_db_user,
        password=settings.app_db_password,
        connect_timeout=5,
    )
    try:
        yield conn
    finally:
        conn.close()


def _exec_fails(conn: psycopg.Connection, sql: str, expect: str = "insufficient_privilege") -> None:
    with conn.cursor() as cur, pytest.raises(psycopg.errors.InsufficientPrivilege):
        try:
            cur.execute(sql)
        except Exception:
            conn.rollback()
            raise


def test_app_role_is_not_superuser(app_conn) -> None:
    with app_conn.cursor() as cur:
        cur.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
        assert cur.fetchone()[0] is False


@pytest.mark.parametrize("table", ["audit_logs", "stock_transactions", "stock_transaction_lines"])
def test_history_tables_are_append_only_for_app_role(app_conn, table: str) -> None:
    _exec_fails(app_conn, f"DELETE FROM {table} WHERE FALSE")


def test_app_role_cannot_update_non_void_columns(app_conn) -> None:
    _exec_fails(app_conn, "UPDATE stock_transactions SET notes = 'x' WHERE FALSE")


def test_app_role_can_update_void_columns(app_conn) -> None:
    with app_conn.cursor() as cur:
        cur.execute("UPDATE stock_transactions SET void_reason = 'x' WHERE FALSE")


def test_app_role_cannot_run_ddl(app_conn) -> None:
    _exec_fails(app_conn, "CREATE TABLE _should_not_exist (id int)")


def test_app_role_cannot_write_alembic_version(app_conn) -> None:
    with app_conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM alembic_version")
        assert cur.fetchone()[0] == 1
    _exec_fails(app_conn, "INSERT INTO alembic_version VALUES ('hack')")


def test_app_role_full_dml_on_master_data(app_conn) -> None:
    with app_conn.cursor() as cur:
        cur.execute(
            "INSERT INTO categories (code, name) VALUES ('_rt1', '_role-test') RETURNING id"
        )
        cid = cur.fetchone()[0]
        cur.execute("DELETE FROM categories WHERE id = %s", (cid,))
    app_conn.commit()
