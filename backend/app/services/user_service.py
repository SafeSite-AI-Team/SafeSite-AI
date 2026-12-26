"""User management service backed by the MongoDB ``users`` collection."""

from __future__ import annotations

import logging
from typing import Any

from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.security import hash_password
from app.models.common import (
    CAMERAS_COLLECTION,
    USERS_COLLECTION,
    normalize_email,
    parse_object_id,
    serialize_id,
)
from app.models.enums import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.user import (
    SupervisorCreateRequest,
    UserProfileUpdateRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services.pagination import build_paginated_response
from app.utils import utc_now

logger = logging.getLogger(__name__)


def serialize_user(doc: dict[str, Any]) -> UserResponse:
    """Serialize a MongoDB user document into a safe ``UserResponse``."""
    return UserResponse(
        id=serialize_id(doc["_id"]),
        email=doc["email"],
        full_name=doc["full_name"],
        role=UserRole(doc["role"]),
        is_active=bool(doc.get("is_active", True)),
        department=doc.get("department"),
        phone=doc.get("phone"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
        last_login_at=doc.get("last_login_at"),
    )


def _get_user_doc_by_id(db: Database[Any], user_id: str) -> dict[str, Any]:
    try:
        oid = parse_object_id(user_id)
    except ValueError as exc:
        raise BadRequestError(message="Invalid user identifier format.") from exc

    try:
        doc = db[USERS_COLLECTION].find_one({"_id": oid})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching user.") from exc

    if doc is None:
        raise NotFoundError(message="User not found.")
    return doc


def _count_active_admins(db: Database[Any]) -> int:
    try:
        return db[USERS_COLLECTION].count_documents(
            {"role": UserRole.ADMIN.value, "is_active": True}
        )
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while checking admins.") from exc


def create_user_document(
    db: Database[Any],
    *,
    email: str,
    full_name: str,
    password: str,
    role: UserRole,
    department: str | None = None,
    phone: str | None = None,
) -> dict[str, Any]:
    """Insert a new user document with Argon2id password hash and UTC timestamps."""
    canonical_email = normalize_email(email)
    now = utc_now()
    document: dict[str, Any] = {
        "email": canonical_email,
        "full_name": full_name.strip(),
        "password_hash": hash_password(password),
        "role": role.value,
        "is_active": True,
        "department": department.strip() if department else None,
        "phone": phone.strip() if phone else None,
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
    }
    try:
        result = db[USERS_COLLECTION].insert_one(document)
    except DuplicateKeyError as exc:
        raise ConflictError(message="An account with this email already exists.") from exc
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while creating user.") from exc

    document["_id"] = result.inserted_id
    logger.info(
        "Created user account.", extra={"user_id": str(result.inserted_id), "role": role.value}
    )
    return document


def create_supervisor(db: Database[Any], payload: SupervisorCreateRequest) -> UserResponse:
    """Create a SUPERVISOR account (ADMIN-only endpoint)."""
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


def list_users(
    db: Database[Any],
    *,
    page: int = 1,
    page_size: int = 20,
    role: UserRole | None = None,
    is_active: bool | None = None,
    search: str | None = None,
) -> PaginatedResponse[UserResponse]:
    """Return a paginated list of users without password hashes."""
    query: dict[str, Any] = {}
    if role is not None:
        query["role"] = role.value
    if is_active is not None:
        query["is_active"] = is_active
    if search and search.strip():
        needle = search.strip()
        query["$or"] = [
            {"email": {"$regex": needle, "$options": "i"}},
            {"full_name": {"$regex": needle, "$options": "i"}},
        ]

    skip = (page - 1) * page_size
    try:
        collection = db[USERS_COLLECTION]
        total = collection.count_documents(query)
        cursor = (
            collection.find(query, {"password_hash": 0})
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )
        items = [serialize_user(doc) for doc in cursor]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing users.") from exc

    return build_paginated_response(items=items, total=total, page=page, page_size=page_size)


def get_user_by_id(db: Database[Any], user_id: str) -> UserResponse:
    """Fetch a single user by ObjectId hex string."""
    return serialize_user(_get_user_doc_by_id(db, user_id))


def update_user(
    db: Database[Any],
    user_id: str,
    payload: UserUpdateRequest,
) -> UserResponse:
    """Update allowed profile fields on a user account (ADMIN action)."""
    existing = _get_user_doc_by_id(db, user_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return serialize_user(existing)

    for key in ("full_name", "department", "phone"):
        if key in updates and isinstance(updates[key], str):
            updates[key] = updates[key].strip() or None
    updates["updated_at"] = utc_now()

    try:
        db[USERS_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[USERS_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating user.") from exc

    return serialize_user(updated or {**existing, **updates})


def update_own_profile(
    db: Database[Any],
    current_user: dict[str, Any],
    payload: UserProfileUpdateRequest,
) -> UserResponse:
    """Allow the authenticated user to update their own safe profile fields."""
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return serialize_user(current_user)

    for key in ("full_name", "department", "phone"):
        if key in updates and isinstance(updates[key], str):
            updates[key] = updates[key].strip() or None
    updates["updated_at"] = utc_now()

    try:
        db[USERS_COLLECTION].update_one({"_id": current_user["_id"]}, {"$set": updates})
        updated = db[USERS_COLLECTION].find_one({"_id": current_user["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating profile.") from exc

    return serialize_user(updated or {**current_user, **updates})


def change_user_role(
    db: Database[Any],
    *,
    user_id: str,
    new_role: UserRole,
    acting_admin: dict[str, Any],
) -> UserResponse:
    """Change a user's RBAC role, preventing removal of the last active ADMIN."""
    existing = _get_user_doc_by_id(db, user_id)
    current_role = UserRole(existing["role"])
    if current_role == new_role:
        return serialize_user(existing)

    if current_role == UserRole.ADMIN and new_role != UserRole.ADMIN:
        if serialize_id(existing["_id"]) == serialize_id(acting_admin["_id"]):
            raise BadRequestError(message="Administrators cannot demote their own account.")
        if existing.get("is_active", True) and _count_active_admins(db) <= 1:
            raise BadRequestError(message="Cannot demote the last active administrator.")

    updates = {"role": new_role.value, "updated_at": utc_now()}
    try:
        db[USERS_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[USERS_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating user role.") from exc

    logger.info(
        "Updated user role.",
        extra={"user_id": user_id, "new_role": new_role.value},
    )
    return serialize_user(updated or {**existing, **updates})


def set_user_active_status(
    db: Database[Any],
    *,
    user_id: str,
    is_active: bool,
    acting_admin: dict[str, Any],
) -> UserResponse:
    """Activate or deactivate a user account safely."""
    existing = _get_user_doc_by_id(db, user_id)
    if not is_active:
        if serialize_id(existing["_id"]) == serialize_id(acting_admin["_id"]):
            raise BadRequestError(message="Administrators cannot deactivate their own account.")
        if existing.get("role") == UserRole.ADMIN.value and existing.get("is_active", True):
            if _count_active_admins(db) <= 1:
                raise BadRequestError(message="Cannot deactivate the last active administrator.")

    updates = {"is_active": is_active, "updated_at": utc_now()}
    try:
        db[USERS_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[USERS_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating user status.") from exc

    logger.info(
        "Updated user active status.",
        extra={"user_id": user_id, "is_active": is_active},
    )
    return serialize_user(updated or {**existing, **updates})


def delete_or_deactivate_user(
    db: Database[Any],
    *,
    user_id: str,
    acting_admin: dict[str, Any],
    hard_delete: bool = False,
) -> str:
    """Safely deactivate (default) or permanently delete a user account."""
    existing = _get_user_doc_by_id(db, user_id)
    target_id = serialize_id(existing["_id"])

    if target_id == serialize_id(acting_admin["_id"]):
        raise BadRequestError(message="Administrators cannot delete their own account.")
    if existing.get("role") == UserRole.ADMIN.value and existing.get("is_active", True):
        if _count_active_admins(db) <= 1:
            raise BadRequestError(message="Cannot remove the last active administrator.")

    if not hard_delete:
        set_user_active_status(db, user_id=user_id, is_active=False, acting_admin=acting_admin)
        return "User deactivated successfully."

    try:
        db[CAMERAS_COLLECTION].update_many(
            {"assigned_supervisor_ids": target_id},
            {"$pull": {"assigned_supervisor_ids": target_id}},
        )
        db[USERS_COLLECTION].delete_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while deleting user.") from exc

    logger.info("Deleted user account.", extra={"user_id": target_id})
    return "User deleted permanently."
