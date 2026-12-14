"""Auth service: login/refresh/logout/change-password (T-203..T-206).

All security rules from REQUIREMENTS §8 live here:

- uniform error text (no username existence disclosure) and a dummy Argon2
  verification for unknown users so timing stays comparable;
- 5 failures lock the account for 15 minutes;
- refresh rotation with family reuse-detection (revokes the family);
- Origin equality for the cookie-only endpoints (CSRF backstop behind
  SameSite=Strict);
- password change revokes every other session (family) and hands back a
  fresh access token so the current one survives the iat revocation rule.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequest, Unauthorized
from app.core.net import client_ip
from app.core.passwords import check_password_policy, hash_password, verify_password
from app.core.tokens import (
    create_access_token,
    hash_refresh_token,
    new_refresh_secret,
)
from app.models.user import RefreshToken, User
from app.services import audit

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
REFRESH_COOKIE = "refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth"
GENERIC_LOGIN_ERROR = "Invalid credentials or account unavailable"

# Constant-cost target for the unknown-user path (never a real password).
_DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ttl() -> tuple[int, int]:
    s = get_settings()
    return s.access_token_ttl_minutes, s.refresh_token_ttl_days


def user_profile(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": {"id": user.role.id, "name": user.role.name},
        "permissions": sorted(p.code for p in user.role.permissions),
        "must_change_password": user.must_change_password,
    }


def _issue_family(db: Session, user: User, request: Request | None) -> tuple[uuid.UUID, str]:
    """Create a refresh token family; returns (family_id, raw_secret)."""
    _, refresh_days = _ttl()
    family = uuid.uuid4()
    raw = new_refresh_secret()
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family,
            token_hash=hash_refresh_token(raw),
            expires_at=_utcnow() + timedelta(days=refresh_days),
            ip_address=client_ip(request),
            user_agent=(request.headers.get("user-agent", "")[:255] if request else None),
        )
    )
    return family, raw


def _access_for(user: User, family: uuid.UUID) -> dict:
    ttl_min, _ = _ttl()
    token, expires_in = create_access_token(user.id, family, get_settings().jwt_secret, ttl_min)
    return {"access_token": token, "expires_in": expires_in, "token_type": "bearer"}


def login(db: Session, request: Request, username: str, password: str) -> dict:
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        verify_password(_DUMMY_HASH, password)  # timing equalisation
        audit.record_detached(
            action="login_failure",
            changes={"reason": "unknown_user", "username": username},
            request=request,
        )
        raise Unauthorized(GENERIC_LOGIN_ERROR)

    now = _utcnow()
    if user.locked_until is not None and user.locked_until > now:
        verify_password(_DUMMY_HASH, password)
        audit.record_detached(
            action="login_failure", user_id=user.id, changes={"reason": "locked"}, request=request
        )
        raise Unauthorized(GENERIC_LOGIN_ERROR)

    if not verify_password(user.password_hash, password):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
            user.failed_login_attempts = 0
        # The raised error rolls the request transaction back; the security
        # state change must survive it.
        db.commit()
        audit.record_detached(
            action="login_failure",
            user_id=user.id,
            changes={"reason": "bad_password"},
            request=request,
        )
        raise Unauthorized(GENERIC_LOGIN_ERROR)

    if not user.is_active:
        audit.record_detached(
            action="login_failure", user_id=user.id, changes={"reason": "inactive"}, request=request
        )
        raise Unauthorized(GENERIC_LOGIN_ERROR)

    # success
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    family, raw = _issue_family(db, user, request)
    audit.record(db, action="login_success", user_id=user.id, request=request)
    return {**_access_for(user, family), "refresh_secret": raw, "user": user_profile(user)}


def check_origin(request: Request) -> None:
    """Same-site backstop for cookie endpoints (CSRF design in §8)."""
    origin = request.headers.get("origin")
    if origin is None:
        return  # non-browser client
    host = request.headers.get("host", "")
    netloc = urlsplit(origin).netloc
    if netloc != host:
        raise BadRequest("Cross-origin request rejected")


def _load_token(db: Session, secret: str) -> RefreshToken:
    row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(secret))
    )
    if row is None:
        raise Unauthorized("Unknown session")
    return row


def refresh(db: Session, request: Request, secret: str) -> dict:
    check_origin(request)
    row = _load_token(db, secret)

    if row.revoked_at is not None:
        # Reuse of a rotated token: kill the whole family and report.
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=_utcnow())
        )
        audit.record(db, action="refresh_reuse", user_id=row.user_id, request=request)
        db.commit()  # family revocation must survive the error rollback
        raise Unauthorized("Session compromised; please log in again")

    if row.expires_at <= _utcnow():
        raise Unauthorized("Session expired; please log in again")

    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Account is no longer available")

    _, refresh_days = _ttl()
    raw = new_refresh_secret()
    replacement = RefreshToken(
        user_id=user.id,
        family_id=row.family_id,
        token_hash=hash_refresh_token(raw),
        expires_at=_utcnow() + timedelta(days=refresh_days),
        ip_address=client_ip(request),
        user_agent=(request.headers.get("user-agent", "")[:255] or None),
    )
    db.add(replacement)
    db.flush()  # get replacement.id
    row.revoked_at = _utcnow()
    row.replaced_by = replacement.id
    return {**_access_for(user, row.family_id), "refresh_secret": raw, "user": user_profile(user)}


def logout(
    db: Session, request: Request, secret: str | None, user_id: int | None, family: uuid.UUID | None
) -> None:
    """Revoke the presented family (cookie) or the caller's family (bearer)."""
    target_family = family
    if secret:
        row = db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(secret))
        )
        if row is not None:
            target_family = row.family_id
    if target_family is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == target_family, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=_utcnow())
        )
    audit.record(db, action="logout", user_id=user_id, request=request)


def change_password(
    db: Session,
    request: Request,
    user: User,
    family: uuid.UUID,
    current_password: str,
    new_password: str,
) -> dict:
    if not verify_password(user.password_hash, current_password):
        raise Unauthorized("Current password is incorrect")
    violations = check_password_policy(new_password)
    if violations:
        raise BadRequest(
            "Password does not meet policy", details=[{"message": v} for v in violations]
        )
    if new_password == current_password:
        raise BadRequest("New password must differ from the current one")

    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.password_changed_at = _utcnow()
    # Other sessions die with their families; the current one survives
    # because a fresh access token is returned below (same sid).
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.family_id != family,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=_utcnow())
    )
    audit.record(
        db,
        action="password_change",
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    return _access_for(user, family)


def set_refresh_cookie(response, secret: str, *, secure: bool) -> None:
    _, days = _ttl()
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=secret,
        max_age=days * 86400,
        httponly=True,
        samesite="strict",
        secure=secure,
        path=REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
