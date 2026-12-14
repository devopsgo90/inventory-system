"""FastAPI application factory."""

from __future__ import annotations

import time
import uuid

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_request_id, set_request_id

API_PREFIX = "/api/v1"


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Assign/propagate a request id for logs and error envelopes."""

    async def dispatch(self, request: Request, call_next) -> Response:
        rid = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        set_request_id(rid)
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        response.headers["X-Request-Id"] = rid
        response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
        return response


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.is_production:
        settings.validate_secrets()

    configure_logging(settings.log_level)

    app = FastAPI(
        title="Inventory Management System API",
        version="0.1.0",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs" if settings.enable_docs else None,
        redoc_url=None,
    )

    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)

    from app.api import api_router

    app.include_router(api_router, prefix=API_PREFIX)

    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        return {"service": "inventory-management-api", "status": "ok"}

    return app
