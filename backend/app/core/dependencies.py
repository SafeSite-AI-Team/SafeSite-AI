"""Reusable FastAPI authentication and RBAC authorization dependencies."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.exceptions import ForbiddenError, ServiceUnavailableError, UnauthorizedError
from app.core.security import decode_access_token
from app.models.common import (
    REVOKED_TOKENS_COLLECTION,
    USERS_COLLECTION,
    parse_object_id,
    serialize_id,
)
from app.models.enums import UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_raw_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """Extract a Bearer token from the Authorization header."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthorizedError(
            message="Missing Bearer authentication token.",
            error_code="missing_token",
        )
    return credentials.credentials.strip()


def get_current_token_payload(
    token: str = Depends(get_raw_bearer_token),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
) -> dict[str, Any]:
    """Validate JWT signature/expiration and ensure its ``jti`` is not revoked."""
    payload = decode_access_token(token, settings)
    jti = payload.get("jti")
    try:
        revoked = db[REVOKED_TOKENS_COLLECTION].find_one({"jti": jti}, {"_id": 1})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while verifying authentication token."
        ) from exc

    if revoked is not None:
        raise UnauthorizedError(
            message="Authentication token has been revoked.",
            error_code="token_revoked",
        )
    return payload


def get_current_user(
    payload: dict[str, Any] = Depends(get_current_token_payload),
    db: Database[Any] = Depends(get_database),
) -> dict[str, Any]:
    """Load the authenticated, active user document from MongoDB."""
    subject = str(payload.get("sub", ""))
    try:
        user_oid = parse_object_id(subject)
    except ValueError as exc:
        raise UnauthorizedError(
            message="Invalid token subject.",
            error_code="invalid_token",
        ) from exc

    try:
        user = db[USERS_COLLECTION].find_one({"_id": user_oid})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while loading authenticated user."
        ) from exc

    if user is None:
        raise UnauthorizedError(
            message="Authenticated user account no longer exists.",
            error_code="invalid_token",
        )
    if not user.get("is_active", False):
        raise UnauthorizedError(
            message="User account is inactive.",
            error_code="inactive_user",
        )
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., dict[str, Any]]:
    """Build a reusable RBAC dependency requiring one of ``allowed_roles``."""
    allowed_values = frozenset(role.value for role in allowed_roles)

    def _role_checker(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        user_role = str(current_user.get("role", ""))
        if user_role not in allowed_values:
            raise ForbiddenError(message="You do not have permission to perform this action.")
        return current_user

    return _role_checker


require_admin = require_roles(UserRole.ADMIN)
require_supervisor_or_admin = require_roles(UserRole.ADMIN, UserRole.SUPERVISOR)


def is_admin(user: dict[str, Any]) -> bool:
    """Return True if the user document holds the ADMIN role."""
    return str(user.get("role", "")) == UserRole.ADMIN.value


def ensure_camera_access(camera: dict[str, Any], current_user: dict[str, Any]) -> None:
    """Verify the current user is allowed to view/reference ``camera``."""
    if is_admin(current_user):
        return
    user_id = serialize_id(current_user["_id"])
    assigned = camera.get("assigned_supervisor_ids") or []
    if user_id not in assigned:
        raise ForbiddenError(message="You are not authorized to access this camera.")
