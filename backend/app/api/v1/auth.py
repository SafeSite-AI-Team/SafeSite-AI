"""Authentication endpoints: register, login, logout, current user, change password."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.dependencies import get_current_token_payload, get_current_user
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.common import MessageResponse
from app.schemas.user import UserResponse
from app.services import auth_service
from app.services.user_service import serialize_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new supervisor account",
    description="Public registration always assigns the SUPERVISOR role.",
)
async def register(
    payload: RegisterRequest,
    db: Database[Any] = Depends(get_database),
) -> UserResponse:
    return auth_service.register_user(db, payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and obtain a JWT access token",
)
async def login(
    payload: LoginRequest,
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
) -> TokenResponse:
    return auth_service.login_user(db, payload, settings)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Logout and revoke the current JWT token",
)
async def logout(
    token_payload: dict[str, Any] = Depends(get_current_token_payload),
    db: Database[Any] = Depends(get_database),
) -> LogoutResponse:
    auth_service.logout_token(db, token_payload)
    return LogoutResponse()


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the currently authenticated user profile",
)
async def get_me(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> UserResponse:
    return serialize_user(current_user)


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change the current user's password",
)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: Database[Any] = Depends(get_database),
) -> MessageResponse:
    auth_service.change_password(db, current_user, payload)
    return MessageResponse(message="Password updated successfully.")
