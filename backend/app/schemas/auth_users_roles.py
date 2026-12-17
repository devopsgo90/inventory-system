"""Request/response models for auth, users, roles (Pydantic, §8 input rules).

Input models forbid unknown fields. Passwords never appear in any response
model.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class _StrictIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- auth ---


class LoginRequest(_StrictIn):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=1024)


class UserProfile(BaseModel):
    id: int
    username: str
    email: str | None
    full_name: str
    role: RoleBrief
    permissions: list[str]
    must_change_password: bool


class RoleBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LoginResponse(BaseModel):
    access_token: str
    expires_in: int
    token_type: str
    user: UserProfile


class ChangePasswordRequest(_StrictIn):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    expires_in: int
    token_type: str


# --- users ---

EMAIL_PATTERN = r"^[^@\s]{1,64}@[^@\s.]+(\.[^@\s.]+)+$"


class UserCreate(_StrictIn):
    # Username is free text (1-50 chars, surrounding whitespace stripped);
    # uniqueness is case-insensitive via the citext column. No character
    # classes are imposed.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    username: str = Field(min_length=1, max_length=50)
    full_name: str = Field(min_length=1, max_length=150)
    email: str | None = Field(default=None, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=1, max_length=128)
    role_id: int


class UserPatch(_StrictIn):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: str | None = Field(default=None, pattern=EMAIL_PATTERN)
    role_id: int | None = None
    is_active: bool | None = None


class ResetPasswordRequest(_StrictIn):
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str | None
    full_name: str
    role: RoleBrief
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None = None
    created_at: datetime


class Page(BaseModel):
    page: int
    page_size: int
    total: int


class UserListResponse(BaseModel):
    items: list[UserOut]
    page: int
    page_size: int
    total: int


# --- roles ---


class PermissionOut(BaseModel):
    code: str
    description: str


class RoleOut(BaseModel):
    id: int
    name: str
    description: str | None
    is_system: bool
    permissions: list[str]


class RoleCreate(_StrictIn):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    permission_codes: list[str] = Field(default_factory=list, max_length=64)


class RolePatch(_StrictIn):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    permission_codes: list[str] | None = Field(default=None, max_length=64)


class RoleListResponse(BaseModel):
    items: list[RoleOut]
