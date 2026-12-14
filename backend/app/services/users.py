"""User management business logic (T-209, FR-USER-01..04, FR-AUTH-07)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, NotFound
from app.core.passwords import check_password_policy, hash_password
from app.models.user import RefreshToken, Role, User
from app.schemas.auth_users_roles import UserCreate, UserPatch
from app.services import audit

ADMIN_ROLE_NAME = "admin"


def utcnow() -> datetime:
    return datetime.now(UTC)


def _active_admin_count(db: Session) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .join(Role, User.role_id == Role.id)
            .where(func.lower(Role.name) == ADMIN_ROLE_NAME, User.is_active.is_(True))
        )
        or 0
    )


def _policy_or_400(password: str) -> None:
    violations = check_password_policy(password)
    if violations:
        raise BadRequest(
            "Password does not meet policy",
            details=[{"message": v} for v in violations],
        )


def get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("User not found")
    return user


def create_user(db: Session, request: Request, actor: User, data: UserCreate) -> User:
    _policy_or_400(data.password)
    if db.get(Role, data.role_id) is None:
        raise BadRequest("role_id does not exist")
    if db.scalar(select(User.id).where(User.username == data.username)):
        raise Conflict("Username is already taken")
    if data.email and db.scalar(select(User.id).where(User.email == data.email)):
        raise Conflict("Email is already taken")

    user = User(
        username=data.username,
        full_name=data.full_name,
        email=data.email,
        password_hash=hash_password(data.password),
        role_id=data.role_id,
        is_active=True,
        # admin-set passwords must be changed by the user (FR-AUTH-07)
        must_change_password=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:  # race on unique constraints
        db.rollback()
        raise Conflict("Username or email is already taken") from exc
    audit.record(
        db,
        action="user_create",
        user_id=actor.id,
        entity_type="user",
        entity_id=user.id,
        changes={"username": user.username, "role_id": user.role_id},
        request=request,
    )
    return user


def update_user(db: Session, request: Request, actor: User, user_id: int, data: UserPatch) -> User:
    user = get_user_or_404(db, user_id)
    fields = data.model_dump(exclude_unset=True)

    if user.id == actor.id:
        if fields.get("is_active") is False:
            raise BadRequest("You cannot deactivate your own account")
        new_role = fields.get("role_id")
        if new_role is not None:
            if db.get(Role, new_role) is None:
                raise BadRequest("role_id does not exist")
            if _is_admin(db, actor) and not _role_is_admin(db, new_role):
                raise BadRequest("You cannot remove your own admin role")
    else:
        if "role_id" in fields and db.get(Role, fields["role_id"]) is None:
            raise BadRequest("role_id does not exist")

    losing_admin = _is_admin(db, user) and (
        fields.get("is_active") is False
        or ("role_id" in fields and not _role_is_admin(db, fields["role_id"]))
    )
    if losing_admin and _active_admin_count(db) <= 1:
        raise Conflict("Cannot remove or deactivate the last active administrator")

    changes: dict = {}
    for field, new in fields.items():
        old = getattr(user, field)
        if old != new:
            changes[field] = {"old": str(old), "new": str(new)}
            setattr(user, field, new)
    if changes:
        audit.record(
            db,
            action="user_update",
            user_id=actor.id,
            entity_type="user",
            entity_id=user.id,
            changes=changes,
            request=request,
        )
    return user


def reset_password(db: Session, request: Request, actor: User, user_id: int, password: str) -> None:
    user = get_user_or_404(db, user_id)
    _policy_or_400(password)
    user.password_hash = hash_password(password)
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    user.password_changed_at = utcnow()
    # force re-authentication everywhere (FR-AUTH-07)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    audit.record(
        db,
        action="user_reset_password",
        user_id=actor.id,
        entity_type="user",
        entity_id=user.id,
        request=request,
    )


def _is_admin(db: Session, user: User) -> bool:
    return _role_is_admin(db, user.role_id)


def _role_is_admin(db: Session, role_id: int) -> bool:
    role = db.get(Role, role_id)
    return bool(role is not None and role.name.lower() == ADMIN_ROLE_NAME)
