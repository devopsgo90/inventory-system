"""Access/refresh token primitives (T-202).

Access: short-lived JWT HS256 carrying user id (``sub``) and the refresh
token family id (``sid``). Permissions are NOT claims — they are read from
the database per request so role changes take effect immediately
(REQUIREMENTS §8).

Refresh: 256-bit URL-safe random secret; only its SHA-256 hex is stored.
Rotation and reuse detection live in the auth service; this module only
creates and verifies material.
"""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid

import jwt

from app.core.errors import Unauthorized

JWT_ALGORITHM = "HS256"
# Clock-skew allowance for iat-based revocation comparisons (seconds).
IAT_LEEWAY_SECONDS = 2


def create_access_token(
    user_id: int, session_id: uuid.UUID, secret: str, ttl_minutes: int
) -> tuple[str, int]:
    """Return (jwt, expires_in_seconds)."""
    now = int(time.time())
    exp = now + ttl_minutes * 60
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "iat": now,
        "exp": exp,
        "iss": "inventory-system",
    }
    token = jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)
    return token, exp - now


def decode_access_token(token: str, secret: str) -> dict:
    """Verify and return claims; raises Unauthorized on anything wrong."""
    try:
        return jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            issuer="inventory-system",
            options={"require": ["sub", "sid", "exp", "iat"]},
        )
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid or expired access token") from exc


def new_refresh_secret() -> str:
    """256 bits of entropy as a URL-safe string."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def is_issued_before(iat_seconds: int, revoked_after: object) -> bool:
    """True when the token was issued before ``revoked_after`` (minus leeway).

    Used to kill access tokens of sessions that outlived a password change.
    ``revoked_after`` is a timezone-aware datetime or None.
    """
    ts = getattr(revoked_after, "timestamp", None)
    if ts is None:
        return False
    return iat_seconds + IAT_LEEWAY_SECONDS < ts()
