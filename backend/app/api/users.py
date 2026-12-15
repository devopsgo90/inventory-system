"""Users API (T-209)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select

from app.core.pagination import PageParams, apply_pagination, apply_sort
from app.deps import CurrentUser, DbSession, require_permission
from app.models.user import User
from app.schemas.auth_users_roles import (
    ResetPasswordRequest,
    UserCreate,
    UserListResponse,
    UserOut,
    UserPatch,
)
from app.services import users as users_service

router = APIRouter(
    prefix="/users",
    tags=["users"],
    dependencies=[Depends(require_permission("user:manage"))],
)

MANAGE = CurrentUser  # actor is the current user; permission enforced by router

_SORTABLE = {
    "username": "username",
    "full_name": "full_name",
    "created_at": "created_at",
    "last_login_at": "last_login_at",
}


@router.get("", response_model=UserListResponse)
def list_users(
    db: DbSession,
    actor: MANAGE,
    page: Annotated[PageParams, Depends()],
    sort: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    role_id: int | None = Query(default=None),
    active: bool | None = Query(default=None),
):
    """FR-USER-01: paged user directory."""
    stmt = select(User)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            or_(User.username.ilike(like), User.full_name.ilike(like), User.email.ilike(like))
        )
    if role_id is not None:
        stmt = stmt.where(User.role_id == role_id)
    if active is not None:
        stmt = stmt.where(User.is_active.is_(active))

    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    stmt = apply_sort(stmt, {k: getattr(User, c) for k, c in _SORTABLE.items()}, sort, "created_at")
    stmt = apply_pagination(stmt, page)
    items = db.scalars(stmt).all()
    return UserListResponse(
        items=[UserOut.model_validate(u) for u in items],
        page=page.page,
        page_size=page.page_size,
        total=total,
    )


@router.post("", response_model=UserOut, status_code=201)
def create_user(payload: UserCreate, request: Request, db: DbSession, actor: MANAGE):
    """FR-USER-02: create a user; the first login must change the password."""
    user = users_service.create_user(db, request, actor, payload)
    return UserOut.model_validate(user)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: DbSession, actor: MANAGE):
    """FR-USER-01: one user's detail."""
    return UserOut.model_validate(users_service.get_user_or_404(db, user_id))


@router.patch("/{user_id}", response_model=UserOut)
def patch_user(user_id: int, payload: UserPatch, request: Request, db: DbSession, actor: MANAGE):
    """FR-USER-03: update profile fields, role, or active flag."""
    user = users_service.update_user(db, request, actor, user_id, payload)
    return UserOut.model_validate(user)


@router.post("/{user_id}/reset-password", status_code=204)
def reset_password(
    user_id: int, payload: ResetPasswordRequest, request: Request, db: DbSession, actor: MANAGE
):
    """FR-USER-04 / FR-AUTH-07: admin-set new password, force change, revoke sessions."""
    users_service.reset_password(db, request, actor, user_id, payload.password)
