"""Camera management service with encrypted stream credential storage."""

from __future__ import annotations

import logging
import socket
import time
from typing import Any
from urllib.parse import urlsplit

from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.config import Settings
from app.core.dependencies import ensure_camera_access, is_admin
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.security import encrypt_secret, parse_and_sanitize_stream_url
from app.models.common import (
    CAMERAS_COLLECTION,
    USERS_COLLECTION,
    parse_object_id,
    serialize_id,
)
from app.models.enums import CameraStatus, CameraType
from app.schemas.camera import (
    CameraCreateRequest,
    CameraProbeResponse,
    CameraResponse,
    CameraUpdateRequest,
)
from app.schemas.common import PaginatedResponse
from app.services.pagination import build_paginated_response
from app.utils import utc_now

logger = logging.getLogger(__name__)


def serialize_camera(doc: dict[str, Any]) -> CameraResponse:
    """Convert a MongoDB camera document into a safe ``CameraResponse``."""
    return CameraResponse(
        id=serialize_id(doc["_id"]),
        camera_id=doc["camera_id"],
        camera_name=doc["camera_name"],
        location=doc["location"],
        description=doc.get("description"),
        camera_type=CameraType(doc["camera_type"]),
        stream_url=doc.get("stream_url_sanitized") or None,
        has_stream_credentials=bool(doc.get("has_stream_credentials", False)),
        status=CameraStatus(doc.get("status", CameraStatus.UNKNOWN.value)),
        assigned_supervisor_ids=list(doc.get("assigned_supervisor_ids") or []),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def _validate_supervisor_ids(db: Database[Any], supervisor_ids: list[str]) -> list[str]:
    unique_ids: list[str] = []
    seen: set[str] = set()
    object_ids = []
    for raw_id in supervisor_ids:
        cleaned = raw_id.strip()
        if not cleaned or cleaned in seen:
            continue
        try:
            object_ids.append(parse_object_id(cleaned))
        except ValueError as exc:
            raise BadRequestError(message=f"Invalid supervisor ID format: {cleaned}") from exc
        seen.add(cleaned)
        unique_ids.append(cleaned)

    if not object_ids:
        return []

    try:
        found_count = db[USERS_COLLECTION].count_documents({"_id": {"$in": object_ids}})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while validating assigned supervisors."
        ) from exc

    if found_count != len(object_ids):
        raise BadRequestError(message="One or more assigned supervisor IDs do not exist.")
    return unique_ids


def _get_camera_doc(db: Database[Any], camera_id: str) -> dict[str, Any]:
    try:
        doc = db[CAMERAS_COLLECTION].find_one({"camera_id": camera_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching camera.") from exc

    if doc is None:
        raise NotFoundError(message=f"Camera '{camera_id}' not found.")
    return doc


def _prepare_stream_fields(stream_url: str | None, settings: Settings) -> dict[str, Any]:
    if not stream_url:
        return {
            "stream_url_sanitized": None,
            "stream_credentials_encrypted": None,
            "has_stream_credentials": False,
        }
    parsed = parse_and_sanitize_stream_url(stream_url)
    encrypted_creds = (
        encrypt_secret(parsed.raw_credentials, settings)
        if parsed.has_credentials and parsed.raw_credentials
        else None
    )
    return {
        "stream_url_sanitized": parsed.sanitized_url,
        "stream_credentials_encrypted": encrypted_creds,
        "has_stream_credentials": parsed.has_credentials,
    }


def create_camera(
    db: Database[Any],
    payload: CameraCreateRequest,
    settings: Settings,
) -> CameraResponse:
    """Register a new camera with redacted URL and encrypted stream credentials."""
    supervisor_ids = _validate_supervisor_ids(db, payload.assigned_supervisor_ids)
    stream_fields = _prepare_stream_fields(payload.stream_url, settings)
    now = utc_now()

    document: dict[str, Any] = {
        "camera_id": payload.camera_id.strip(),
        "camera_name": payload.camera_name.strip(),
        "location": payload.location.strip(),
        "description": payload.description.strip() if payload.description else None,
        "camera_type": payload.camera_type.value,
        **stream_fields,
        "status": payload.status.value,
        "assigned_supervisor_ids": supervisor_ids,
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = db[CAMERAS_COLLECTION].insert_one(document)
    except DuplicateKeyError as exc:
        raise ConflictError(message=f"Camera '{payload.camera_id}' already exists.") from exc
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while registering camera.") from exc

    document["_id"] = result.inserted_id
    # Never log stream_url or credentials.
    logger.info(
        "Registered camera.",
        extra={"camera_id": document["camera_id"], "camera_type": document["camera_type"]},
    )
    return serialize_camera(document)


def list_cameras(
    db: Database[Any],
    *,
    current_user: dict[str, Any],
    page: int = 1,
    page_size: int = 20,
    status_filter: CameraStatus | None = None,
    camera_type: CameraType | None = None,
) -> PaginatedResponse[CameraResponse]:
    """List cameras respecting RBAC (supervisors only see assigned cameras)."""
    query: dict[str, Any] = {}
    if not is_admin(current_user):
        query["assigned_supervisor_ids"] = serialize_id(current_user["_id"])
    if status_filter is not None:
        query["status"] = status_filter.value
    if camera_type is not None:
        query["camera_type"] = camera_type.value

    skip = (page - 1) * page_size
    try:
        collection = db[CAMERAS_COLLECTION]
        total = collection.count_documents(query)
        cursor = (
            collection.find(query, {"stream_credentials_encrypted": 0})
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )
        items = [serialize_camera(doc) for doc in cursor]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing cameras.") from exc

    return build_paginated_response(items=items, total=total, page=page, page_size=page_size)


def get_camera(
    db: Database[Any],
    camera_id: str,
    current_user: dict[str, Any],
) -> CameraResponse:
    """Retrieve a single camera after verifying supervisor authorization."""
    doc = _get_camera_doc(db, camera_id)
    ensure_camera_access(doc, current_user)
    return serialize_camera(doc)


def update_camera(
    db: Database[Any],
    camera_id: str,
    payload: CameraUpdateRequest,
    settings: Settings,
) -> CameraResponse:
    """Update camera metadata or rotate stream URL/credentials."""
    existing = _get_camera_doc(db, camera_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return serialize_camera(existing)

    if "camera_name" in updates and updates["camera_name"] is not None:
        updates["camera_name"] = updates["camera_name"].strip()
    if "location" in updates and updates["location"] is not None:
        updates["location"] = updates["location"].strip()
    if "description" in updates and isinstance(updates["description"], str):
        updates["description"] = updates["description"].strip() or None
    if "camera_type" in updates and updates["camera_type"] is not None:
        updates["camera_type"] = updates["camera_type"].value
    if "stream_url" in updates:
        raw_url = updates.pop("stream_url")
        updates.update(_prepare_stream_fields(raw_url, settings))

    updates["updated_at"] = utc_now()
    try:
        db[CAMERAS_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[CAMERAS_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating camera.") from exc

    logger.info("Updated camera.", extra={"camera_id": camera_id})
    return serialize_camera(updated or {**existing, **updates})


def assign_camera_supervisors(
    db: Database[Any],
    camera_id: str,
    supervisor_ids: list[str],
) -> CameraResponse:
    """Replace the list of supervisors authorized for a camera."""
    existing = _get_camera_doc(db, camera_id)
    validated_ids = _validate_supervisor_ids(db, supervisor_ids)
    updates = {"assigned_supervisor_ids": validated_ids, "updated_at": utc_now()}
    try:
        db[CAMERAS_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[CAMERAS_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while assigning supervisors."
        ) from exc

    logger.info(
        "Updated camera supervisor assignments.",
        extra={"camera_id": camera_id, "supervisor_count": len(validated_ids)},
    )
    return serialize_camera(updated or {**existing, **updates})


def update_camera_status(
    db: Database[Any],
    camera_id: str,
    status_value: CameraStatus,
) -> CameraResponse:
    """Update a camera's operational status."""
    existing = _get_camera_doc(db, camera_id)
    updates = {"status": status_value.value, "updated_at": utc_now()}
    try:
        db[CAMERAS_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[CAMERAS_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while updating camera status."
        ) from exc

    logger.info(
        "Updated camera status.",
        extra={"camera_id": camera_id, "status": status_value.value},
    )
    return serialize_camera(updated or {**existing, **updates})


def delete_or_deactivate_camera(
    db: Database[Any],
    camera_id: str,
    *,
    hard_delete: bool = False,
) -> str:
    """Mark a camera INACTIVE (default) or delete it permanently."""
    existing = _get_camera_doc(db, camera_id)
    if not hard_delete:
        update_camera_status(db, camera_id, CameraStatus.INACTIVE)
        return "Camera deactivated successfully."

    try:
        db[CAMERAS_COLLECTION].delete_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while deleting camera.") from exc

    logger.info("Deleted camera.", extra={"camera_id": camera_id})
    return "Camera deleted permanently."


_DEFAULT_PORTS = {"rtsp": 554, "rtsps": 322, "http": 80, "https": 443}


def probe_camera_connection(
    db: Database[Any],
    camera_id: str,
    current_user: dict[str, Any],
    settings: Settings,
) -> CameraProbeResponse:
    """Safely check TCP reachability of a camera endpoint without exposing credentials.

    Never reads video frames, never records footage, never logs URLs/credentials,
    and explicitly reports that RTSP auth and video decoding are unverified.
    """
    doc = _get_camera_doc(db, camera_id)
    ensure_camera_access(doc, current_user)
    cam_type = CameraType(doc["camera_type"])
    now = utc_now()

    if cam_type not in {CameraType.RTSP, CameraType.HTTP}:
        return CameraProbeResponse(
            camera_id=camera_id,
            camera_type=cam_type,
            probe_status="unsupported_type",
            reachable=False,
            note=f"Network reachability probe does not apply to camera type '{cam_type.value}'.",
            checked_at=now,
        )

    sanitized_url = (doc.get("stream_url_sanitized") or "").strip()
    if not sanitized_url:
        return CameraProbeResponse(
            camera_id=camera_id,
            camera_type=cam_type,
            probe_status="no_stream_url",
            reachable=False,
            note="No stream URL is configured for this camera.",
            checked_at=now,
        )

    parts = urlsplit(sanitized_url)
    scheme = (parts.scheme or "").lower()
    if scheme not in _DEFAULT_PORTS:
        return CameraProbeResponse(
            camera_id=camera_id,
            camera_type=cam_type,
            probe_status="unsupported_scheme",
            reachable=False,
            note="Only rtsp, rtsps, http, and https endpoints can be probed safely.",
            checked_at=now,
        )

    host = parts.hostname
    if not host:
        return CameraProbeResponse(
            camera_id=camera_id,
            camera_type=cam_type,
            probe_status="invalid_endpoint",
            reachable=False,
            note="Configured stream URL does not contain a valid hostname.",
            checked_at=now,
        )

    port = parts.port or _DEFAULT_PORTS[scheme]
    timeout = settings.camera_probe_timeout_seconds
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return CameraProbeResponse(
            camera_id=camera_id,
            camera_type=cam_type,
            probe_status="reachable",
            reachable=True,
            latency_ms=latency_ms,
            stream_auth_verified=False,
            video_frames_verified=False,
            note=(
                "TCP endpoint accepted connection. RTSP/HTTP authentication and live "
                "frame decoding are NOT verified by this diagnostic."
            ),
            checked_at=now,
        )
    except OSError as exc:
        logger.info(
            "Camera TCP probe unreachable.",
            extra={"camera_id": camera_id, "error_type": type(exc).__name__},
        )
        return CameraProbeResponse(
            camera_id=camera_id,
            camera_type=cam_type,
            probe_status="unreachable",
            reachable=False,
            stream_auth_verified=False,
            video_frames_verified=False,
            note=f"TCP connection failed ({type(exc).__name__}) within {timeout:.1f}s timeout.",
            checked_at=now,
        )
