"""Roles & permission catalogue API (T-210)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.deps import CurrentUser, DbSession, require_permission
from app.schemas.auth_users_roles import (
    PermissionOut,
    RoleCreate,
    RoleListResponse,
    RoleOut,
    RolePatch,
)
from app.services import roles as roles_service

router = APIRouter(tags=["roles"])

# Dedicated routers so /permissions can require role:manage while /roles
# listing is reachable by user:manage as well (6.2 table).
_perm_router = APIRouter(
    prefix="/permissions", tags=["roles"], dependencies=[Depends(require_permission("role:manage"))]
)
_roles_router = APIRouter(prefix="/roles", tags=["roles"])


@_perm_router.get("", response_model=list[PermissionOut])
def list_permissions(db: DbSession):
    """FR-ROLE-01: the fixed permission catalogue."""
    return roles_service.list_permissions(db)


@_roles_router.get(
    "",
    response_model=RoleListResponse,
    dependencies=[Depends(require_permission("user:manage", "role:manage"))],
)
def list_roles(db: DbSession):
    """FR-ROLE-02: every role with its permission set."""
    return RoleListResponse(items=roles_service.list_roles(db))


@_roles_router.post(
    "",
    response_model=RoleOut,
    status_code=201,
    dependencies=[Depends(require_permission("role:manage"))],
)
def create_role(payload: RoleCreate, request: Request, db: DbSession, actor: CurrentUser):
    """FR-ROLE-02: create a custom role."""
    return roles_service.create_role(db, request, actor, payload)


@_roles_router.get(
    "/{role_id}", response_model=RoleOut, dependencies=[Depends(require_permission("role:manage"))]
)
def get_role(role_id: int, db: DbSession):
    """FR-ROLE-02: role detail."""
    role = roles_service._role_or_404(db, role_id)
    return roles_service.role_out(role)


@_roles_router.patch(
    "/{role_id}", response_model=RoleOut, dependencies=[Depends(require_permission("role:manage"))]
)
def patch_role(
    role_id: int, payload: RolePatch, request: Request, db: DbSession, actor: CurrentUser
):
    """FR-ROLE-03: rename or re-grant permissions; system roles are protected."""
    return roles_service.update_role(db, request, actor, role_id, payload)


@_roles_router.delete(
    "/{role_id}", status_code=204, dependencies=[Depends(require_permission("role:manage"))]
)
def delete_role(role_id: int, request: Request, db: DbSession, actor: CurrentUser):
    """FR-ROLE-04: delete an unused non-system role."""
    roles_service.delete_role(db, request, actor, role_id)


router.include_router(_perm_router)
router.include_router(_roles_router)
