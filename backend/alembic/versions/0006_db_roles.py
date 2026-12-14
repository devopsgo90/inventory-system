"""Database roles and grants (T-108).

Creates the restricted application login role and grants per REQUIREMENTS
section 5.3:

- owner (migration) role keeps everything; it is the only role that may
  run DDL. The API never sees its credentials (compose gives them only to
  the migrate container).
- the application role gets full DML on normal tables; NO DELETE on
  audit_logs, stock_transactions and stock_transaction_lines; UPDATE on
  stock_transactions is restricted to the void columns (status,
  voided_by, voided_at, void_reason); SELECT only on alembic_version
  (readiness probe); USAGE on all sequences for identity inserts.
- default privileges are set for the current (owner) role so tables created
  by later migrations are covered automatically. An append-only table must
  REVOKE DELETE from the application role inside the migration that creates
  it.

Roles are cluster-level while grants are per-database, so the downgrade
revokes this database's grants and default privileges but keeps the role
itself: other databases (for instance inventory_test) may still depend on
it, and re-running the upgrade recreates it idempotently.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from psycopg import sql as psql

revision: str = "0006_db_roles"
down_revision: str | None = "0005_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FULL_DML = [
    "roles", "permissions", "role_permissions", "users", "refresh_tokens",
    "categories", "warehouses", "items", "stock_levels",
    "transaction_counters",
]
# append-only: history is never deletable by the application
_NO_DELETE = ["audit_logs", "stock_transactions", "stock_transaction_lines"]


def _app_role() -> str:
    role = os.environ.get("APP_DB_USER", "inventory_app")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise ValueError("APP_DB_USER must be a lowercase identifier")
    return role


def _app_password() -> str:
    pw = os.environ.get("APP_DB_PASSWORD", "")
    if not pw:
        raise RuntimeError("APP_DB_PASSWORD must be set to create the role")
    return pw


def upgrade() -> None:
    role = _app_role()
    conn = op.get_bind()
    raw = conn.connection  # psycopg connection for composed SQL

    exists = conn.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}
    ).scalar()
    stmt = (
        psql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
            psql.Identifier(role), psql.Literal(_app_password()))
        if not exists
        else psql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
            psql.Identifier(role), psql.Literal(_app_password()))
    )
    raw.execute(stmt)

    ident = psql.Identifier(role)
    raw.execute(psql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(ident))

    for table in _FULL_DML:
        raw.execute(psql.SQL(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {} TO {}"
        ).format(psql.Identifier(table), ident))

    for table in _NO_DELETE:
        if table == "stock_transactions":
            # voiding is the only permitted update, and only these columns
            cols = psql.SQL(", ").join(map(psql.Identifier,
                                           ["status", "voided_by",
                                            "voided_at", "void_reason"]))
            raw.execute(psql.SQL(
                "GRANT SELECT, INSERT ON TABLE {} TO {}"
            ).format(psql.Identifier(table), ident))
            raw.execute(psql.SQL(
                "GRANT UPDATE ({}) ON TABLE {} TO {}"
            ).format(cols, psql.Identifier(table), ident))
        else:
            raw.execute(psql.SQL(
                "GRANT SELECT, INSERT, UPDATE ON TABLE {} TO {}"
            ).format(psql.Identifier(table), ident))

    raw.execute(psql.SQL(
        "GRANT SELECT ON TABLE alembic_version TO {}").format(ident))
    raw.execute(psql.SQL(
        "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {}"
    ).format(ident))

    # future tables created by the owner role are covered automatically
    raw.execute(psql.SQL(
        "ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public"
        " GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}").format(ident))
    raw.execute(psql.SQL(
        "ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public"
        " GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {}").format(ident))


def downgrade() -> None:
    role = _app_role()
    raw = op.get_bind().connection
    ident = psql.Identifier(role)
    raw.execute(psql.SQL(
        "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(ident))
    raw.execute(psql.SQL(
        "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {}").format(ident))
    raw.execute(psql.SQL("REVOKE USAGE ON SCHEMA public FROM {}").format(ident))
    raw.execute(psql.SQL(
        "ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public"
        " REVOKE ALL ON TABLES FROM {}").format(ident))
    raw.execute(psql.SQL(
        "ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public"
        " REVOKE ALL ON SEQUENCES FROM {}").format(ident))
    # the login role itself is cluster-level: kept on purpose (see docstring)
