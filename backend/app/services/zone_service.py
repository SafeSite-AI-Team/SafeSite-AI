"""Safety zone management service backed by the MongoDB ``zones`` collection."""

from __future__ import annotations

import logging
from typing import Any

from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.dependencies import ensure_camera_access, is_admin
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.models.common import CAMERAS_COLLECTION, ZONES_COLLECTION, serialize_id
from app.models.enums import ZoneType
from app.schemas.common import PaginatedResponse
from app.schemas.zone import ZoneCreateRequest, ZonePoint, ZoneResponse, ZoneUpdateRequest
from app.services.pagination import build_paginated_response
from app.utils import utc_now

logger = logging.getLogger(__name__)


def serialize_zone(doc: dict[str, Any]) -> ZoneResponse:
    """Serialize a MongoDB zone document into ``ZoneResponse``."""
    return ZoneResponse(
        id=serialize_id(doc["_id"]),
        zone_id=doc["zone_id"],
        zone_name=doc["zone_name"],
        camera_id=doc["camera_id"],
        zone_type=ZoneType(doc["zone_type"]),
        description=doc.get("description"),
        coordinates=[ZonePoint(**pt) for pt in doc.get("coordinates", [])],
        enabled=bool(doc.get("enabled", True)),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def _ensure_camera_exists(db: Database[Any], camera_id: str) -> dict[str, Any]:
    try:
        camera = db[CAMERAS_COLLECTION].find_one({"camera_id": camera_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while validating camera.") from exc

    if camera is None:
        raise BadRequestError(message=f"Referenced camera '{camera_id}' does not exist.")
    return camera


def _get_zone_doc(db: Database[Any], zone_id: str) -> dict[str, Any]:
    try:
        doc = db[ZONES_COLLECTION].find_one({"zone_id": zone_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching zone.") from exc

    if doc is None:
        raise NotFoundError(message=f"Zone '{zone_id}' not found.")
    return doc


def _authorized_camera_ids(db: Database[Any], current_user: dict[str, Any]) -> list[str]:
    user_id = serialize_id(current_user["_id"])
    try:
        docs = db[CAMERAS_COLLECTION].find({"assigned_supervisor_ids": user_id}, {"camera_id": 1})
        return [doc["camera_id"] for doc in docs]
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while resolving authorized cameras."
        ) from exc


def create_zone(db: Database[Any], payload: ZoneCreateRequest) -> ZoneResponse:
    """Create a polygon safety zone linked to an existing camera."""
    _ensure_camera_exists(db, payload.camera_id)
    now = utc_now()
    document: dict[str, Any] = {
        "zone_id": payload.zone_id.strip(),
        "zone_name": payload.zone_name.strip(),
        "camera_id": payload.camera_id.strip(),
        "zone_type": payload.zone_type.value,
        "description": payload.description.strip() if payload.description else None,
        "coordinates": [pt.model_dump() for pt in payload.coordinates],
        "enabled": payload.enabled,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = db[ZONES_COLLECTION].insert_one(document)
    except DuplicateKeyError as exc:
        raise ConflictError(message=f"Zone '{payload.zone_id}' already exists.") from exc
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while creating zone.") from exc

    document["_id"] = result.inserted_id
    logger.info(
        "Created safety zone.",
        extra={"zone_id": document["zone_id"], "camera_id": document["camera_id"]},
    )
    return serialize_zone(document)


def list_zones(
    db: Database[Any],
    *,
    current_user: dict[str, Any],
    page: int = 1,
    page_size: int = 20,
    camera_id: str | None = None,
    zone_type: ZoneType | None = None,
    enabled: bool | None = None,
) -> PaginatedResponse[ZoneResponse]:
    """List safety zones filtered by RBAC camera permissions."""
    query: dict[str, Any] = {}
    if not is_admin(current_user):
        allowed_cameras = _authorized_camera_ids(db, current_user)
        if camera_id is not None:
            if camera_id not in allowed_cameras:
                return build_paginated_response(items=[], total=0, page=page, page_size=page_size)
            query["camera_id"] = camera_id
        else:
            query["camera_id"] = {"$in": allowed_cameras}
    elif camera_id is not None:
        query["camera_id"] = camera_id

    if zone_type is not None:
        query["zone_type"] = zone_type.value
    if enabled is not None:
        query["enabled"] = enabled

    skip = (page - 1) * page_size
    try:
        collection = db[ZONES_COLLECTION]
        total = collection.count_documents(query)
        cursor = collection.find(query).sort("created_at", DESCENDING).skip(skip).limit(page_size)
        items = [serialize_zone(doc) for doc in cursor]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing zones.") from exc

    return build_paginated_response(items=items, total=total, page=page, page_size=page_size)


def get_zone(
    db: Database[Any],
    zone_id: str,
    current_user: dict[str, Any],
) -> ZoneResponse:
    """Retrieve a single zone after checking camera authorization."""
    doc = _get_zone_doc(db, zone_id)
    if not is_admin(current_user):
        camera = _ensure_camera_exists(db, doc["camera_id"])
        ensure_camera_access(camera, current_user)
    return serialize_zone(doc)


def update_zone(db: Database[Any], zone_id: str, payload: ZoneUpdateRequest) -> ZoneResponse:
    """Update a safety zone's configuration."""
    existing = _get_zone_doc(db, zone_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return serialize_zone(existing)

    if "camera_id" in updates and updates["camera_id"] is not None:
        updates["camera_id"] = updates["camera_id"].strip()
        _ensure_camera_exists(db, updates["camera_id"])
    if "zone_name" in updates and updates["zone_name"] is not None:
        updates["zone_name"] = updates["zone_name"].strip()
    if "description" in updates and isinstance(updates["description"], str):
        updates["description"] = updates["description"].strip() or None
    if "zone_type" in updates and updates["zone_type"] is not None:
        updates["zone_type"] = updates["zone_type"].value
    if "coordinates" in updates and updates["coordinates"] is not None:
        updates["coordinates"] = [
            pt.model_dump() if isinstance(pt, ZonePoint) else pt for pt in updates["coordinates"]
        ]

    updates["updated_at"] = utc_now()
    try:
        db[ZONES_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[ZONES_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating zone.") from exc

    logger.info("Updated safety zone.", extra={"zone_id": zone_id})
    return serialize_zone(updated or {**existing, **updates})


def set_zone_enabled(db: Database[Any], zone_id: str, enabled: bool) -> ZoneResponse:
    """Enable or disable a safety zone."""
    existing = _get_zone_doc(db, zone_id)
    updates = {"enabled": enabled, "updated_at": utc_now()}
    try:
        db[ZONES_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[ZONES_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating zone status.") from exc

    logger.info("Updated zone enabled status.", extra={"zone_id": zone_id, "enabled": enabled})
    return serialize_zone(updated or {**existing, **updates})


def delete_or_deactivate_zone(
    db: Database[Any],
    zone_id: str,
    *,
    hard_delete: bool = False,
) -> str:
    """Disable a zone (default) or delete it permanently."""
    existing = _get_zone_doc(db, zone_id)
    if not hard_delete:
        set_zone_enabled(db, zone_id, enabled=False)
        return "Safety zone disabled successfully."

    try:
        db[ZONES_COLLECTION].delete_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while deleting zone.") from exc

    logger.info("Deleted safety zone.", extra={"zone_id": zone_id})
    return "Safety zone deleted permanently."
