"""Audit log browsing (T-507, FR-AUD-02).

Read-only list over audit_logs with the §6.2 filters. The table is
append-only for the application role, so there is nothing else to expose.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core.pagination import PageParams, apply_pagination, apply_sort
from app.deps import DbSession, require_permission
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.reporting import AuditLogList, AuditLogRow

router = APIRouter(prefix="/audit-logs", tags=["audit"])

_view = Depends(require_permission("audit:view"))


def _as_str(v: object) -> str | None:
    return None if v is None else str(v)


@router.get("", response_model=AuditLogList, dependencies=[_view])
def list_audit_logs(
    db: DbSession,
    page: Annotated[PageParams, Depends()],
    sort: str | None = Query(default=None, max_length=50),
    user_id: int | None = Query(default=None),
    action: str | None = Query(default=None, max_length=50),
    entity_type: str | None = Query(default=None, max_length=50),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
):
    """FR-AUD-02: who did what and when, newest first."""
    stmt = select(AuditLog, User.username).outerjoin(User, User.id == AuditLog.user_id)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if date_from is not None:
        stmt = stmt.where(AuditLog.created_at >= datetime.combine(date_from, datetime.min.time()))
    if date_to is not None:
        stmt = stmt.where(
            AuditLog.created_at
            < datetime.combine(date.fromordinal(date_to.toordinal() + 1), datetime.min.time())
        )

    total = (
        db.scalar(
            select(func.count()).select_from(
                stmt.with_only_columns(AuditLog.id).order_by(None).subquery()
            )
        )
        or 0
    )
    stmt = apply_sort(
        stmt,
        {"created_at": AuditLog.created_at, "id": AuditLog.id, "action": AuditLog.action},
        sort,
        "-created_at",
    )
    stmt = apply_pagination(stmt, page)

    items = []
    for log, username in db.execute(stmt):
        items.append(
            AuditLogRow(
                id=log.id,
                user_id=log.user_id,
                username=username,
                action=log.action,
                entity_type=log.entity_type,
                entity_id=log.entity_id,
                changes=log.changes,
                ip_address=_as_str(log.ip_address),
                request_id=_as_str(log.request_id),
                created_at=log.created_at,
            )
        )
    return AuditLogList(items=items, page=page.page, page_size=page.page_size, total=int(total))
