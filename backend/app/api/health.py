"""Health and readiness endpoints (NFR-07, T-414)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db.session import get_engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness: process is up."""
    return {"status": "ok"}


def _reconciliation_drift_for_admin(request: Request) -> int | None:
    """Ledger-vs-balance drift count, visible only to a valid admin caller.

    Never leaks anything for anonymous/unauthorised probes (T-414).
    """
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    try:
        from app.core.config import get_settings
        from app.core.tokens import decode_access_token
        from app.db.session import get_session_factory
        from app.models.user import User
        from app.services.stock import reconciliation_drift

        claims = decode_access_token(token, get_settings().jwt_secret)
        with get_session_factory()() as db:
            user = db.get(User, int(claims["sub"]))
            if user is None or not user.is_active:
                return None
            if user.role.name.lower() != "admin":
                return None
            return len(reconciliation_drift(db))
    except Exception:
        return None


@router.get("/health/ready")
def ready(request: Request) -> JSONResponse:
    """Readiness: DB reachable and migrations at head.

    Admins with a valid bearer additionally see ``reconciliation_drift``,
    the number of (item, warehouse) pairs whose maintained balance no
    longer equals the posted-ledger sum (NFR-03 safety net).
    """
    detail: dict[str, object] = {"database": "unknown", "migrations": "unknown"}
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            detail["database"] = "ok"
            try:
                current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            except Exception:
                conn.rollback()
                current = None
            detail["migrations"] = current or "none"
        ok = bool(current)
    except Exception:
        detail["database"] = "unreachable"
        ok = False
    status_code = 200 if ok else 503
    body = {"status": "ready" if ok else "not_ready", **detail}
    drift = _reconciliation_drift_for_admin(request)
    if drift is not None:
        body["reconciliation_drift"] = drift
    return JSONResponse(body, status_code=status_code)
