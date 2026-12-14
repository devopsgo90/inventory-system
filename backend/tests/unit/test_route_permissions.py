"""T-208: every non-public API route declares a permission requirement.

Walks the FastAPI route table (including lazily-included routers, which
this FastAPI version keeps as _IncludedRouter wrappers) and asserts that
each /api/v1 endpoint either carries a ``require_permission`` dependency
or is explicitly listed below as public or authenticated-only.
"""

from __future__ import annotations

from fastapi.routing import APIRoute

from app.deps import RequirePermission
from app.main import create_app

# No credentials at all.
PUBLIC_PATHS = {
    "/api/v1/health",
    "/api/v1/health/ready",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
}
# Require a valid bearer/cookie session but intentionally no permission code.
AUTHENTICATED_ONLY_PATHS = {
    "/api/v1/auth/logout",
    "/api/v1/auth/me",
    "/api/v1/auth/change-password",
}


def _route_entries(routes, prefix: str = ""):
    for r in routes:
        incl = getattr(r, "original_router", None)
        if incl is not None:  # _IncludedRouter
            ctx = getattr(r, "include_context", None)
            sub_prefix = prefix + (getattr(ctx, "prefix", "") or "")
            yield from _route_entries(incl.routes, sub_prefix)
        elif isinstance(r, APIRoute):
            yield prefix + r.path, r


def _permissions_of(route: APIRoute) -> set[str]:
    found: set[str] = set()

    def walk(dependant) -> None:
        call = getattr(dependant, "call", None)
        codes = getattr(call, "permission_codes", None)
        if codes:
            found.update(codes)
        elif isinstance(call, RequirePermission):
            found.update(call.permission_codes)
        for sub in getattr(dependant, "dependencies", []):
            walk(sub)

    walk(route.dependant)
    return found


def test_non_public_routes_declare_permissions() -> None:
    app = create_app()
    api_routes = list(_route_entries(app.routes))
    assert len(api_routes) >= 15, f"route table unexpectedly small: {len(api_routes)}"

    missing = []
    for path, route in api_routes:
        if not path.startswith("/api/v1"):
            continue
        if path in PUBLIC_PATHS or path in AUTHENTICATED_ONLY_PATHS:
            continue
        if not _permissions_of(route):
            missing.append(f"{sorted(route.methods)} {path}")
    assert not missing, "routes without require_permission: " + "; ".join(missing)


def test_permission_codes_exist_in_catalogue() -> None:
    from app.core.permissions import PERMISSIONS

    app = create_app()
    used: set[str] = set()
    for _, route in _route_entries(app.routes):
        used |= _permissions_of(route)
    assert used, "no permission-protected routes found"
    unknown = used - set(PERMISSIONS)
    assert not unknown, f"routes require unknown permission codes: {unknown}"
