"""User management and self-service profile endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.core.database import get_database
from app.core.dependencies import get_current_user, require_admin
from app.models.enums import UserRole
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.user import (
    SupervisorCreateRequest,
    UserProfileUpdateRequest,
    UserResponse,
    UserRoleUpdateRequest,
    UserStatusUpdateRequest,
    UserUpdateRequest,
)
from app.services import user_service

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user profile",
)
async def get_my_profile(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> UserResponse:
    return user_service.serialize_user(current_user)


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update current user profile",
    description="Users may update their name, department, and phone — never role or active status.",
)
async def update_my_profile(
    payload: UserProfileUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: Database[Any] = Depends(get_database),
) -> UserResponse:
    return user_service.update_own_profile(db, current_user, payload)


@router.post(
    "/supervisors",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a supervisor account (Admin only)",
)
async def create_supervisor(
    payload: SupervisorCreateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> UserResponse:
    return user_service.create_supervisor(db, payload)


@router.get(
    "",
    response_model=PaginatedResponse[UserResponse],
    summary="List users with pagination (Admin only)",
)
async def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    role: UserRole | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> PaginatedResponse[UserResponse]:
    return user_service.list_users(
        db,
        page=page,
        page_size=page_size,
        role=role,
        is_active=is_active,
        search=search,
    )


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    summary="Get user by ID (Admin only)",
)
async def get_user(
    user_id: str,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> UserResponse:
    return user_service.get_user_by_id(db, user_id)


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    summary="Update user details (Admin only)",
)
async def update_user(
    user_id: str,
    payload: UserUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> UserResponse:
    return user_service.update_user(db, user_id, payload)


@router.patch(
    "/{user_id}/role",
    response_model=UserResponse,
    summary="Change a user's RBAC role (Admin only)",
)
async def change_user_role(
    user_id: str,
    payload: UserRoleUpdateRequest,
    acting_admin: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> UserResponse:
    return user_service.change_user_role(
        db,
        user_id=user_id,
        new_role=payload.role,
        acting_admin=acting_admin,
    )


@router.patch(
    "/{user_id}/status",
    response_model=UserResponse,
    summary="Activate or deactivate a user account (Admin only)",
)
async def set_user_status(
    user_id: str,
    payload: UserStatusUpdateRequest,
    acting_admin: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> UserResponse:
    return user_service.set_user_active_status(
        db,
        user_id=user_id,
        is_active=payload.is_active,
        acting_admin=acting_admin,
    )


@router.delete(
    "/{user_id}",
    response_model=MessageResponse,
    summary="Deactivate or delete a user account (Admin only)",
)
async def delete_user(
    user_id: str,
    hard_delete: bool = Query(default=False),
    acting_admin: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> MessageResponse:
    message = user_service.delete_or_deactivate_user(
        db,
        user_id=user_id,
        acting_admin=acting_admin,
        hard_delete=hard_delete,
    )
    return MessageResponse(message=message)
