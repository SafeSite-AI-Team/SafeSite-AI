"""Pydantic schemas for user management endpoints."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import UserRole


class UserResponse(BaseModel):
    """Safe public representation of a user account (never exposes password hash)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    department: str | None = None
    phone: str | None = None
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None


class SupervisorCreateRequest(BaseModel):
    """Admin payload for creating a supervisor account."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    department: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)


class UserUpdateRequest(BaseModel):
    """Admin payload for updating user details (role/status have dedicated endpoints)."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)


class UserProfileUpdateRequest(BaseModel):
    """Self-service profile update payload (strictly forbids role/status changes)."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)


class UserRoleUpdateRequest(BaseModel):
    """Admin payload for updating a user's RBAC role."""

    model_config = ConfigDict(extra="forbid")

    role: UserRole


class UserStatusUpdateRequest(BaseModel):
    """Admin payload for activating or deactivating a user account."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool
