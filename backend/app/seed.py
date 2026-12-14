"""Idempotent reference-data seed: permissions, system roles, admin user.

Run after `alembic upgrade head` (the migrate container chains both), or via
`make seed`. Safe to run repeatedly.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.core.permissions import DEFAULT_ROLES, PERMISSIONS
from app.db.session import get_engine, session_scope
from app.models.user import Permission, Role, User

logger = logging.getLogger("app.seed")


def seed_reference_data(db: Session) -> dict[str, int]:
    """Upsert permissions, system roles, and the bootstrap admin.

    Returns counters for logging/tests. Does not commit (caller's unit of work).
    """
    counts = {"permissions_created": 0, "permissions_updated": 0,
              "roles_created": 0, "users_created": 0}

    # --- permissions: fixed catalogue, full sync ---
    existing_perms = {p.code: p for p in db.scalars(select(Permission))}
    for code, description in PERMISSIONS.items():
        if code in existing_perms:
            perm = existing_perms[code]
            if perm.description != description:
                perm.description = description
                counts["permissions_updated"] += 1
        else:
            perm = Permission(code=code, description=description)
            db.add(perm)
            db.flush()
            counts["permissions_created"] += 1
        existing_perms[code] = perm

    # --- system roles: definition comes from code, always re-synced ---
    all_perms = list(existing_perms.values())
    existing_roles = {r.name.lower(): r for r in db.scalars(select(Role))}
    for role_name, perm_codes in DEFAULT_ROLES.items():
        role = existing_roles.get(role_name.lower())
        wanted = all_perms if role_name == "Admin" else [
            existing_perms[c] for c in perm_codes
        ]
        if role is None:
            role = Role(name=role_name, is_system=True, permissions=wanted)
            db.add(role)
            counts["roles_created"] += 1
        else:
            role.is_system = True
            role.permissions = wanted
        db.flush()
        existing_roles[role_name.lower()] = role

    # --- bootstrap admin: created once, never overwritten ---
    settings = get_settings()
    admin_role = existing_roles["admin"]
    admin = db.scalar(
        select(User).where(User.username == settings.bootstrap_admin_username)
    )
    if admin is None and settings.bootstrap_admin_password:
        admin = User(
            username=settings.bootstrap_admin_username,
            full_name=settings.bootstrap_admin_full_name,
            password_hash=hash_password(settings.bootstrap_admin_password),
            role_id=admin_role.id,
            is_active=True,
            must_change_password=True,
        )
        db.add(admin)
        counts["users_created"] += 1
        logger.info("bootstrap admin user '%s' created", admin.username)
    elif admin is None and not settings.bootstrap_admin_password:
        logger.warning(
            "BOOTSTRAP_ADMIN_PASSWORD not set; no admin user was created. "
            "Set it in .env and run the seed again."
        )

    db.commit()
    return counts


def main() -> None:
    from app.core.logging import configure_logging

    settings = get_settings()
    configure_logging(settings.log_level)
    engine = get_engine()
    with session_scope() as db:
        counts = seed_reference_data(db)
    logger.info("seed finished: %s", counts)
    engine.dispose()


if __name__ == "__main__":
    main()
