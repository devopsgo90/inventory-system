"""Role management business logic (T-210, FR-ROLE-02..04)."""

from __future__ import annotations

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.core.permissions import PERMISSIONS
from app.models.user import Permission, Role, User
from app.schemas.auth_users_roles import RoleCreate, RolePatch
from app.services import audit

ADMIN_ROLE_NAME = "admin"


def _role_or_404(db: Session, role_id: int) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise NotFound("Role not found")
    return role


def _validate_codes(db: Session, codes: list[str]) -> list[Permission]:
    unknown = [c for c in codes if c not in PERMISSIONS]
    if unknown:
        raise BadRequest("Unknown permission codes", details=[{"code": c} for c in unknown])
    perms = db.scalars(select(Permission).where(Permission.code.in_(codes))).all()
    found = {p.code for p in perms}
    missing = [c for c in codes if c not in found]
    if missing:  # catalogue drift; seed should prevent it
        raise BadRequest("Permission codes not in database", details=[{"code": c} for c in missing])
    return list(perms)


def _codes_of(role: Role) -> list[str]:
    return sorted(p.code for p in role.permissions)


def role_out(role: Role) -> dict:
    return {
        "id": role.id,
        "name": role.name,
        "description": role.description,
        "is_system": role.is_system,
        "permissions": _codes_of(role),
    }


def list_roles(db: Session) -> list[dict]:
    roles = db.scalars(select(Role).order_by(Role.name)).all()
    return [role_out(r) for r in roles]


def create_role(db: Session, request: Request, actor: User, data: RoleCreate) -> dict:
    if db.scalar(select(Role.id).where(func.lower(Role.name) == data.name.lower())):
        raise Conflict("Role name is already taken")
    perms = _validate_codes(db, data.permission_codes)
    role = Role(name=data.name, description=data.description, is_system=False, permissions=perms)
    db.add(role)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("Role name is already taken") from exc
    audit.record(
        db,
        action="role_create",
        user_id=actor.id,
        entity_type="role",
        entity_id=role.id,
        changes={"name": role.name, "permissions": _codes_of(role)},
        request=request,
    )
    return role_out(role)


def update_role(db: Session, request: Request, actor: User, role_id: int, data: RolePatch) -> dict:
    role = _role_or_404(db, role_id)
    if role.name.lower() == ADMIN_ROLE_NAME:
        # FR-ROLE-03: every role except Admin may be edited
        raise Forbidden("The Admin role cannot be modified")
    fields = data.model_dump(exclude_unset=True)
    if "name" in fields:
        clash = db.scalar(
            select(Role.id).where(
                func.lower(Role.name) == fields["name"].lower(), Role.id != role.id
            )
        )
        if clash:
            raise Conflict("Role name is already taken")
        role.name = fields["name"]
    if "description" in fields:
        role.description = fields["description"]
    if "permission_codes" in fields:
        role.permissions = _validate_codes(db, fields["permission_codes"])
    audit.record(
        db,
        action="role_update",
        user_id=actor.id,
        entity_type="role",
        entity_id=role.id,
        changes=fields,
        request=request,
    )
    return role_out(role)


def delete_role(db: Session, request: Request, actor: User, role_id: int) -> None:
    role = _role_or_404(db, role_id)
    if role.is_system:
        raise BadRequest("System roles cannot be deleted")
    in_use = db.scalar(select(func.count()).select_from(User).where(User.role_id == role.id))
    if in_use:
        raise Conflict("Role still has users")
    db.delete(role)  # secondary role_permissions rows cascade
    audit.record(
        db,
        action="role_delete",
        user_id=actor.id,
        entity_type="role",
        entity_id=role_id,
        changes={"name": role.name},
        request=request,
    )


def list_permissions(db: Session) -> list[dict]:
    perms = db.scalars(select(Permission).order_by(Permission.code)).all()
    return [{"code": p.code, "description": p.description} for p in perms]
