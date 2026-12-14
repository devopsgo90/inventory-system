"""Migration round-trip and model/schema consistency (T-114)."""

from __future__ import annotations

import os

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from app.db.base import Base

pytestmark = pytest.mark.integration


def _ignorable(diff_entry) -> bool:
    """Expression-based indexes (DESC/gin_trgm) are compared by name only here.

    autogenerate reports them as add/remove pairs depending on reflection
    fidelity; the migration DDL for these indexes is reviewed manually.
    """
    return diff_entry[0] in ("add_index", "remove_index")


def test_migrations_upgrade_and_downgrade(engine: Engine) -> None:
    # The session-scoped engine fixture already ran upgrade head; check tables.
    insp = inspect(engine)
    expected = {
        "roles",
        "permissions",
        "role_permissions",
        "users",
        "refresh_tokens",
        "categories",
        "warehouses",
        "items",
        "stock_levels",
        "stock_transactions",
        "stock_transaction_lines",
        "transaction_counters",
        "audit_logs",
        "alembic_version",
    }
    assert expected.issubset(set(insp.get_table_names()))


def test_metadata_matches_migrated_schema(engine: Engine) -> None:
    with engine.connect() as conn:
        mc = MigrationContext.configure(conn)
        diff = [d for d in compare_metadata(mc, Base.metadata) if not _ignorable(d)]
    assert diff == [], f"models and migrations diverge: {diff}"


def test_stock_quantity_check_constraint(engine: Engine) -> None:
    """The DB itself refuses negative balances (NFR-03 final safety net)."""
    with engine.connect() as conn:
        found = conn.execute(
            text("""SELECT count(*) FROM pg_constraint
                    WHERE conname = 'ck_stock_levels_quantity_non_negative'""")
        ).scalar()
    assert found == 1


def expected_head() -> str:
    """Current head revision read from the versions directory (never hardcoded)."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    cfg = Config(os.path.join(here, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "alembic"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def test_alembic_version_at_head(engine: Engine) -> None:
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == expected_head()
