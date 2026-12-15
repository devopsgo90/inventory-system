"""Auth endpoints (T-203..T-206)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Cookie, Request, Response

from app.core.config import get_settings
from app.core.errors import Unauthorized
from app.core.tokens import decode_access_token
from app.deps import CurrentUser, DbSession
from app.schemas.auth_users_roles import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    TokenResponse,
    UserProfile,
)
from app.services import auth
from app.services.auth import REFRESH_COOKIE

router = APIRouter(prefix="/auth", tags=["auth"])


def _bearer_family_claims(request: Request) -> tuple[int, uuid.UUID] | None:
    """Best-effort decode for /logout (cookie or bearer both acceptable)."""
    header = request.headers.get("Authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value:
        return None
    try:
        claims = decode_access_token(value, get_settings().jwt_secret)
        return int(claims["sub"]), uuid.UUID(claims["sid"])
    except (Unauthorized, KeyError, ValueError):
        return None


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: DbSession):
    """FR-AUTH-01/05: exchange credentials for tokens; five failures lock the account."""
    result = auth.login(db, request, payload.username, payload.password)
    auth.set_refresh_cookie(
        response, result.pop("refresh_secret"), secure=get_settings().is_production
    )
    return result


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    db: DbSession,
    refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
):
    """FR-AUTH-03: rotate the refresh cookie; token reuse revokes the session family."""
    if not refresh_token:
        raise Unauthorized("No session cookie")
    result = auth.refresh(db, request, refresh_token)
    auth.set_refresh_cookie(
        response, result.pop("refresh_secret"), secure=get_settings().is_production
    )
    return TokenResponse(**result)


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    db: DbSession,
    refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
):
    """FR-AUTH-02: revoke the current session and clear the cookie."""
    claims = _bearer_family_claims(request)
    if not refresh_token and claims is None:
        raise Unauthorized("Nothing to log out")
    auth.logout(
        db,
        request,
        refresh_token,
        user_id=claims[0] if claims else None,
        family=claims[1] if claims else None,
    )
    auth.clear_refresh_cookie(response)


@router.get("/me", response_model=UserProfile)
def me(user: CurrentUser):
    """Profile and permission codes of the authenticated user."""
    return auth.user_profile(user)


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    payload: ChangePasswordRequest, request: Request, user: CurrentUser, db: DbSession
):
    """FR-AUTH-04/08: change your own password; clears the forced-change gate."""
    family: uuid.UUID = request.state.session_id
    result = auth.change_password(
        db, request, user, family, payload.current_password, payload.new_password
    )
    return TokenResponse(**result)
