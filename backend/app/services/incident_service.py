"""Incident retrieval, workflow status updates, and protected evidence access service."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.core.dependencies import ensure_camera_access, is_admin
from app.core.exceptions import BadRequestError, NotFoundError, ServiceUnavailableError
from app.models.common import (
    CAMERAS_COLLECTION,
    EVIDENCE_COLLECTION,
    INCIDENTS_COLLECTION,
    serialize_id,
)
from app.models.enums import (
    EvidenceMediaType,
    IncidentEventType,
    IncidentStatus,
    RuleSeverity,
)
from app.schemas.common import PaginatedResponse
from app.schemas.incident import EvidenceResponse, IncidentResponse
from app.services.pagination import build_paginated_response
from app.utils import utc_now
from app.vision.evidence_store import resolve_safe_evidence_path

logger = logging.getLogger(__name__)


def serialize_incident(doc: dict[str, Any]) -> IncidentResponse:
    """Serialize a MongoDB incident document into ``IncidentResponse``."""
    return IncidentResponse(
        id=serialize_id(doc["_id"]),
        incident_id=doc["incident_id"],
        event_type=IncidentEventType(doc["event_type"]),
        status=IncidentStatus(doc.get("status", IncidentStatus.OPEN.value)),
        severity=RuleSeverity(doc["severity"]),
        camera_id=doc["camera_id"],
        video_id=doc["video_id"],
        zone_id=doc.get("zone_id"),
        rule_id=doc["rule_id"],
        rule_name=doc["rule_name"],
        track_id=doc.get("track_id"),
        confidence=float(doc["confidence"]),
        frame_index=int(doc["frame_index"]),
        timestamp_seconds=float(doc["timestamp_seconds"]),
        timestamp=doc["timestamp"],
        bbox=dict(doc.get("bbox") or {}),
        details=doc.get("details", ""),
        evidence_id=doc.get("evidence_id"),
        processing_metadata=dict(doc.get("processing_metadata") or {}),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def serialize_evidence(doc: dict[str, Any]) -> EvidenceResponse:
    """Serialize evidence metadata without exposing internal storage paths."""
    return EvidenceResponse(
        id=serialize_id(doc["_id"]),
        evidence_id=doc["evidence_id"],
        incident_id=doc["incident_id"],
        video_id=doc["video_id"],
        camera_id=doc["camera_id"],
        media_type=EvidenceMediaType(doc["media_type"]),
        size_bytes=int(doc["size_bytes"]),
        sha256=doc["sha256"],
        width=int(doc["width"]),
        height=int(doc["height"]),
        frame_index=int(doc["frame_index"]),
        timestamp_seconds=float(doc["timestamp_seconds"]),
        captured_at=doc["captured_at"],
        created_at=doc["created_at"],
    )


def _authorized_camera_ids(db: Database[Any], current_user: dict[str, Any]) -> list[str]:
    user_id = serialize_id(current_user["_id"])
    try:
        docs = db[CAMERAS_COLLECTION].find(
            {"assigned_supervisor_ids": user_id},
            {"camera_id": 1},
        )
        return [doc["camera_id"] for doc in docs]
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while resolving authorized cameras."
        ) from exc


def _authorize_camera_id(
    db: Database[Any],
    camera_id: str,
    current_user: dict[str, Any],
) -> None:
    if is_admin(current_user):
        return
    try:
        camera = db[CAMERAS_COLLECTION].find_one({"camera_id": camera_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while checking camera access."
        ) from exc
    if camera is None:
        raise NotFoundError(message=f"Camera '{camera_id}' not found.")
    ensure_camera_access(camera, current_user)


def _get_incident_doc(db: Database[Any], incident_id: str) -> dict[str, Any]:
    try:
        doc = db[INCIDENTS_COLLECTION].find_one({"incident_id": incident_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching incident.") from exc
    if doc is None:
        raise NotFoundError(message=f"Incident '{incident_id}' not found.")
    return doc


def list_incidents(
    db: Database[Any],
    *,
    current_user: dict[str, Any],
    page: int = 1,
    page_size: int = 20,
    camera_id: str | None = None,
    video_id: str | None = None,
    event_type: IncidentEventType | None = None,
    severity: RuleSeverity | None = None,
    status_filter: IncidentStatus | None = None,
) -> PaginatedResponse[IncidentResponse]:
    """List incidents scoped to authorized cameras."""
    query: dict[str, Any] = {}
    if not is_admin(current_user):
        allowed = _authorized_camera_ids(db, current_user)
        if camera_id is not None:
            if camera_id not in allowed:
                return build_paginated_response(items=[], total=0, page=page, page_size=page_size)
            query["camera_id"] = camera_id
        else:
            query["camera_id"] = {"$in": allowed}
    elif camera_id is not None:
        query["camera_id"] = camera_id

    if video_id is not None:
        query["video_id"] = video_id
    if event_type is not None:
        query["event_type"] = event_type.value
    if severity is not None:
        query["severity"] = severity.value
    if status_filter is not None:
        query["status"] = status_filter.value

    skip = (page - 1) * page_size
    try:
        collection = db[INCIDENTS_COLLECTION]
        total = collection.count_documents(query)
        cursor = collection.find(query).sort("timestamp", DESCENDING).skip(skip).limit(page_size)
        items = [serialize_incident(doc) for doc in cursor]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing incidents.") from exc

    return build_paginated_response(items=items, total=total, page=page, page_size=page_size)


def get_incident(
    db: Database[Any],
    incident_id: str,
    current_user: dict[str, Any],
) -> IncidentResponse:
    """Retrieve a single incident after enforcing camera authorization."""
    doc = _get_incident_doc(db, incident_id)
    _authorize_camera_id(db, doc["camera_id"], current_user)
    return serialize_incident(doc)


def update_incident_status(
    db: Database[Any],
    incident_id: str,
    status_value: IncidentStatus,
    current_user: dict[str, Any],
) -> IncidentResponse:
    """Update incident status (Admins or Supervisors assigned to the camera)."""
    doc = _get_incident_doc(db, incident_id)
    _authorize_camera_id(db, doc["camera_id"], current_user)

    updates = {"status": status_value.value, "updated_at": utc_now()}
    try:
        db[INCIDENTS_COLLECTION].update_one({"_id": doc["_id"]}, {"$set": updates})
        updated = db[INCIDENTS_COLLECTION].find_one({"_id": doc["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while updating incident status."
        ) from exc

    logger.info(
        "Updated incident status.",
        extra={"incident_id": incident_id, "status": status_value.value},
    )
    return serialize_incident(updated or {**doc, **updates})


def list_incident_evidence(
    db: Database[Any],
    incident_id: str,
    current_user: dict[str, Any],
) -> list[EvidenceResponse]:
    """Return evidence metadata linked to an incident after verifying authorization."""
    incident = _get_incident_doc(db, incident_id)
    _authorize_camera_id(db, incident["camera_id"], current_user)
    try:
        docs = (
            db[EVIDENCE_COLLECTION]
            .find({"incident_id": incident_id})
            .sort("created_at", DESCENDING)
        )
        return [serialize_evidence(doc) for doc in docs]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing evidence.") from exc


def get_evidence_file(
    db: Database[Any],
    *,
    incident_id: str,
    evidence_id: str,
    current_user: dict[str, Any],
    settings: Settings,
) -> tuple[Path, str]:
    """Resolve and authorize a captured evidence image file on disk."""
    incident = _get_incident_doc(db, incident_id)
    _authorize_camera_id(db, incident["camera_id"], current_user)

    try:
        ev_doc = db[EVIDENCE_COLLECTION].find_one(
            {"incident_id": incident_id, "evidence_id": evidence_id}
        )
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching evidence.") from exc

    if ev_doc is None:
        raise NotFoundError(
            message=f"Evidence '{evidence_id}' not found for incident '{incident_id}'."
        )

    try:
        file_path = resolve_safe_evidence_path(settings.evidence_dir, ev_doc["relative_path"])
    except ValueError as exc:
        raise BadRequestError(message="Invalid evidence storage path.") from exc

    if not file_path.is_file():
        raise NotFoundError(message="Evidence image file is missing from server storage.")

    return file_path, str(ev_doc.get("media_type", EvidenceMediaType.IMAGE_JPEG.value))
