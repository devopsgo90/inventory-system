"""Shared API dependencies: DB session, current user, permissions (T-207).

Deny by default: business routes MUST carry ``require_permission`` and a
unit test walks the route table to prove it (T-208). The
``must_change_password`` gate is enforced here too, so no business endpoint
can forget it; only the auth routes that do not use ``require_permission``
(/auth/me, /auth/change-password, /auth/logout) stay reachable while the
flag is set.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Forbidden, Unauthorized
from app.core.tokens import decode_access_token, is_issued_before
from app.db.session import get_session
from app.models.user import User

DbSession = Annotated[Session, Depends(get_session)]


def _bearer_token(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value:
        raise Unauthorized("Authentication required")
    return value


def current_user(request: Request, db: DbSession) -> User:
    """Resolve the caller from the access token; 401 on anything invalid."""
    settings = get_settings()
    claims = decode_access_token(_bearer_token(request), settings.jwt_secret)
    try:
        user_id = int(claims["sub"])
        session_id = uuid.UUID(claims["sid"])
    except (KeyError, ValueError) as exc:
        raise Unauthorized("Invalid access token") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Invalid or expired access token")
    if is_issued_before(int(claims["iat"]), user.password_changed_at):
        raise Unauthorized("Session revoked; obtain a new token")

    request.state.user_id = user.id
    request.state.session_id = session_id
    return user


CurrentUser = Annotated[User, Depends(current_user)]


class RequirePermission:
    """Dependency: caller must hold at least one of ``codes``.

    Exposes ``permission_codes`` so the route-table audit (T-208) can see
    the declared requirement. Constructed via ``require_permission``.
    """

    def __init__(self, *codes: str) -> None:
        if not codes:
            raise ValueError("require_permission needs at least one code")
        self.permission_codes = frozenset(codes)

    def __call__(self, user: CurrentUser) -> User:
        if user.must_change_password:
            err = Forbidden("Password change required before using the system")
            err.code = "PASSWORD_CHANGE_REQUIRED"
            raise err
        have = {p.code for p in user.role.permissions}
        if not have.intersection(self.permission_codes):
            raise Forbidden("Insufficient permissions")
        return user


def require_permission(*codes: str) -> RequirePermission:
    return RequirePermission(*codes)
