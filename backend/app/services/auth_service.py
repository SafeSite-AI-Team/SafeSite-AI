"""Authentication service: registration, login, token revocation, password change."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.models.common import REVOKED_TOKENS_COLLECTION, USERS_COLLECTION, normalize_email
from app.models.enums import UserRole
from app.schemas.auth import ChangePasswordRequest, LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user import UserResponse
from app.services.user_service import create_user_document, serialize_user
from app.utils import utc_now

logger = logging.getLogger(__name__)


def register_user(db: Database[Any], payload: RegisterRequest) -> UserResponse:
    """Register a new user account. Public registration always creates SUPERVISOR."""
    doc = create_user_document(
        db,
        email=str(payload.email),
        full_name=payload.full_name,
        password=payload.password,
        role=UserRole.SUPERVISOR,
        department=payload.department,
        phone=payload.phone,
    )
    return serialize_user(doc)


def login_user(
    db: Database[Any],
    payload: LoginRequest,
    settings: Settings,
) -> TokenResponse:
    """Authenticate email/password and issue a signed JWT access token."""
    canonical_email = normalize_email(str(payload.email))
    try:
        user = db[USERS_COLLECTION].find_one({"email": canonical_email})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error during login.") from exc

    if user is None or not verify_password(payload.password, user.get("password_hash", "")):
        raise UnauthorizedError(
            message="Invalid email or password.",
            error_code="invalid_credentials",
        )

    if not user.get("is_active", False):
        raise UnauthorizedError(
            message="User account is inactive.",
            error_code="inactive_user",
        )

    now = utc_now()
    try:
        db[USERS_COLLECTION].update_one(
            {"_id": user["_id"]},
            {"$set": {"last_login_at": now, "updated_at": now}},
        )
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error updating login timestamp.") from exc

    user["last_login_at"] = now
    user["updated_at"] = now

    role = UserRole(user["role"])
    token_data = create_access_token(
        subject=str(user["_id"]),
        role=role,
        settings=settings,
    )
    logger.info("User logged in.", extra={"user_id": str(user["_id"]), "role": role.value})
    return TokenResponse(
        access_token=token_data.token,
        expires_in=token_data.expires_in,
        expires_at=token_data.expires_at,
        user=serialize_user(user),
    )


def logout_token(db: Database[Any], token_payload: dict[str, Any]) -> None:
    """Revoke the active JWT by recording its ``jti`` until token expiry."""
    jti = str(token_payload.get("jti", ""))
    exp_ts = token_payload.get("exp")
    if not jti or exp_ts is None:
        raise UnauthorizedError(message="Invalid authentication token.", error_code="invalid_token")

    expires_at = datetime.fromtimestamp(int(exp_ts), tz=UTC)
    doc = {
        "jti": jti,
        "user_id": str(token_payload.get("sub", "")),
        "revoked_at": utc_now(),
        "expires_at": expires_at,
    }
    try:
        db[REVOKED_TOKENS_COLLECTION].insert_one(doc)
    except DuplicateKeyError:
        # Already revoked — treat logout idempotently.
        return
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while revoking token.") from exc

    logger.info("Revoked JWT token on logout.", extra={"user_id": doc["user_id"]})


def change_password(
    db: Database[Any],
    current_user: dict[str, Any],
    payload: ChangePasswordRequest,
) -> None:
    """Verify current password and update stored Argon2id password hash."""
    if not verify_password(payload.current_password, current_user.get("password_hash", "")):
        raise UnauthorizedError(
            message="Current password is incorrect.",
            error_code="invalid_credentials",
        )
    if payload.new_password == payload.current_password:
        raise BadRequestError(message="New password must differ from the current password.")

    now = utc_now()
    try:
        db[USERS_COLLECTION].update_one(
            {"_id": current_user["_id"]},
            {"$set": {"password_hash": hash_password(payload.new_password), "updated_at": now}},
        )
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating password.") from exc

    logger.info("User changed password.", extra={"user_id": str(current_user["_id"])})
