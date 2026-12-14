"""Health and readiness endpoints (NFR-07)."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db.session import get_engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness: process is up."""
    return {"status": "ok"}


@router.get("/health/ready")
def ready() -> JSONResponse:
    """Readiness: DB reachable and migrations at head."""
    detail: dict[str, str] = {"database": "unknown", "migrations": "unknown"}
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            detail["database"] = "ok"
            try:
                current = conn.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar()
            except Exception:
                conn.rollback()
                current = None
            detail["migrations"] = current or "none"
        ok = bool(current)
    except Exception as exc:
        detail["database"] = "unreachable"
        ok = False
    status_code = 200 if ok else 503
    return JSONResponse({"status": "ready" if ok else "not_ready", **detail},
                        status_code=status_code)
