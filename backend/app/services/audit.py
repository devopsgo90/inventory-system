"""Audit trail writer (T-211, FR-AUD-01).

Events relevant to security go to ``audit_logs`` in the caller's
transaction. Failures that end in a rollback (bad login) use
``record_detached`` so the row survives the rollback in its own
transaction. The application DB role has no DELETE on this table, which
is exactly the point.
"""

from __future__ import annotations

import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.logging import get_request_id
from app.core.net import client_ip
from app.db.session import session_scope
from app.models.audit import AuditLog


def _request_id_uuid() -> uuid.UUID | None:
    try:
        return uuid.UUID(get_request_id())
    except ValueError:
        return None


def _ip(request: Request | None) -> str | None:
    return client_ip(request)


def record(
    db: Session,
    *,
    action: str,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    changes: dict | None = None,
    request: Request | None = None,
) -> None:
    """Append an audit row to the current transaction."""
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            changes=changes,
            ip_address=_ip(request),
            request_id=_request_id_uuid(),
        )
    )


def record_detached(**kwargs) -> None:
    """Audit that must survive a rollback of the request transaction."""
    kwargs.pop("db", None)
    db = session_scope()
    try:
        record(db, **kwargs)
        db.commit()
    finally:
        db.close()
