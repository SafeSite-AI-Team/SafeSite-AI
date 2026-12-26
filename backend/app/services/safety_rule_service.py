"""Safety rules configuration service backed by the ``safety_rules`` collection."""

from __future__ import annotations

import logging
from typing import Any

from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.dependencies import is_admin
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.models.common import (
    CAMERAS_COLLECTION,
    SAFETY_RULES_COLLECTION,
    ZONES_COLLECTION,
    serialize_id,
)
from app.models.enums import RuleSeverity, RuleType
from app.schemas.common import PaginatedResponse
from app.schemas.safety_rule import (
    SafetyRuleCreateRequest,
    SafetyRuleResponse,
    SafetyRuleUpdateRequest,
)
from app.services.pagination import build_paginated_response
from app.utils import utc_now

logger = logging.getLogger(__name__)


def serialize_rule(doc: dict[str, Any]) -> SafetyRuleResponse:
    """Serialize a MongoDB safety rule document into ``SafetyRuleResponse``."""
    return SafetyRuleResponse(
        id=serialize_id(doc["_id"]),
        rule_id=doc["rule_id"],
        rule_name=doc["rule_name"],
        rule_type=RuleType(doc["rule_type"]),
        description=doc.get("description"),
        severity=RuleSeverity(doc["severity"]),
        enabled=bool(doc.get("enabled", True)),
        camera_ids=list(doc.get("camera_ids") or []),
        zone_ids=list(doc.get("zone_ids") or []),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def _dedupe(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        cleaned = item.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def _validate_references(
    db: Database[Any],
    *,
    camera_ids: list[str],
    zone_ids: list[str],
) -> tuple[list[str], list[str]]:
    clean_cameras = _dedupe(camera_ids)
    clean_zones = _dedupe(zone_ids)

    try:
        if clean_cameras:
            found_cameras = db[CAMERAS_COLLECTION].count_documents(
                {"camera_id": {"$in": clean_cameras}}
            )
            if found_cameras != len(clean_cameras):
                raise BadRequestError(message="One or more referenced camera_ids do not exist.")
        if clean_zones:
            found_zones = db[ZONES_COLLECTION].count_documents({"zone_id": {"$in": clean_zones}})
            if found_zones != len(clean_zones):
                raise BadRequestError(message="One or more referenced zone_ids do not exist.")
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while validating rule references."
        ) from exc

    return clean_cameras, clean_zones


def _get_rule_doc(db: Database[Any], rule_id: str) -> dict[str, Any]:
    try:
        doc = db[SAFETY_RULES_COLLECTION].find_one({"rule_id": rule_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching safety rule.") from exc

    if doc is None:
        raise NotFoundError(message=f"Safety rule '{rule_id}' not found.")
    return doc


def create_rule(db: Database[Any], payload: SafetyRuleCreateRequest) -> SafetyRuleResponse:
    """Create a configurable safety rule (configuration only; no CV execution)."""
    camera_ids, zone_ids = _validate_references(
        db,
        camera_ids=payload.camera_ids,
        zone_ids=payload.zone_ids,
    )
    now = utc_now()
    document: dict[str, Any] = {
        "rule_id": payload.rule_id.strip(),
        "rule_name": payload.rule_name.strip(),
        "rule_type": payload.rule_type.value,
        "description": payload.description.strip() if payload.description else None,
        "severity": payload.severity.value,
        "enabled": payload.enabled,
        "camera_ids": camera_ids,
        "zone_ids": zone_ids,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = db[SAFETY_RULES_COLLECTION].insert_one(document)
    except DuplicateKeyError as exc:
        raise ConflictError(message=f"Safety rule '{payload.rule_id}' already exists.") from exc
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while creating safety rule.") from exc

    document["_id"] = result.inserted_id
    logger.info(
        "Created safety rule.",
        extra={"rule_id": document["rule_id"], "rule_type": document["rule_type"]},
    )
    return serialize_rule(document)


def list_rules(
    db: Database[Any],
    *,
    current_user: dict[str, Any],
    page: int = 1,
    page_size: int = 20,
    rule_type: RuleType | None = None,
    severity: RuleSeverity | None = None,
    enabled: bool | None = None,
) -> PaginatedResponse[SafetyRuleResponse]:
    """List safety rules. Supervisors see enabled rules only."""
    query: dict[str, Any] = {}
    if not is_admin(current_user):
        # Supervisors view enabled safety rules only.
        query["enabled"] = True
    elif enabled is not None:
        query["enabled"] = enabled

    if rule_type is not None:
        query["rule_type"] = rule_type.value
    if severity is not None:
        query["severity"] = severity.value

    skip = (page - 1) * page_size
    try:
        collection = db[SAFETY_RULES_COLLECTION]
        total = collection.count_documents(query)
        cursor = collection.find(query).sort("created_at", DESCENDING).skip(skip).limit(page_size)
        items = [serialize_rule(doc) for doc in cursor]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing safety rules.") from exc

    return build_paginated_response(items=items, total=total, page=page, page_size=page_size)


def get_rule(
    db: Database[Any],
    rule_id: str,
    current_user: dict[str, Any],
) -> SafetyRuleResponse:
    """Retrieve a single safety rule. Supervisors may only access enabled rules."""
    doc = _get_rule_doc(db, rule_id)
    if not is_admin(current_user) and not doc.get("enabled", False):
        raise ForbiddenError(message="Supervisors may only view enabled safety rules.")
    return serialize_rule(doc)


def update_rule(
    db: Database[Any],
    rule_id: str,
    payload: SafetyRuleUpdateRequest,
) -> SafetyRuleResponse:
    """Update safety rule metadata, severity, enabled flag, or target scope."""
    existing = _get_rule_doc(db, rule_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return serialize_rule(existing)

    if "rule_name" in updates and updates["rule_name"] is not None:
        updates["rule_name"] = updates["rule_name"].strip()
    if "description" in updates and isinstance(updates["description"], str):
        updates["description"] = updates["description"].strip() or None
    if "rule_type" in updates and updates["rule_type"] is not None:
        updates["rule_type"] = updates["rule_type"].value
    if "severity" in updates and updates["severity"] is not None:
        updates["severity"] = updates["severity"].value

    if "camera_ids" in updates or "zone_ids" in updates:
        target_cameras = updates.get("camera_ids", existing.get("camera_ids", [])) or []
        target_zones = updates.get("zone_ids", existing.get("zone_ids", [])) or []
        clean_cameras, clean_zones = _validate_references(
            db,
            camera_ids=target_cameras,
            zone_ids=target_zones,
        )
        updates["camera_ids"] = clean_cameras
        updates["zone_ids"] = clean_zones

    updates["updated_at"] = utc_now()
    try:
        db[SAFETY_RULES_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[SAFETY_RULES_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while updating safety rule.") from exc

    logger.info("Updated safety rule.", extra={"rule_id": rule_id})
    return serialize_rule(updated or {**existing, **updates})


def set_rule_enabled(db: Database[Any], rule_id: str, enabled: bool) -> SafetyRuleResponse:
    """Enable or disable a safety rule."""
    existing = _get_rule_doc(db, rule_id)
    updates = {"enabled": enabled, "updated_at": utc_now()}
    try:
        db[SAFETY_RULES_COLLECTION].update_one({"_id": existing["_id"]}, {"$set": updates})
        updated = db[SAFETY_RULES_COLLECTION].find_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while updating safety rule status."
        ) from exc

    logger.info("Updated rule enabled status.", extra={"rule_id": rule_id, "enabled": enabled})
    return serialize_rule(updated or {**existing, **updates})


def delete_rule(db: Database[Any], rule_id: str, *, hard_delete: bool = False) -> str:
    """Disable a rule (default) or delete it permanently."""
    existing = _get_rule_doc(db, rule_id)
    if not hard_delete:
        set_rule_enabled(db, rule_id, enabled=False)
        return "Safety rule disabled successfully."

    try:
        db[SAFETY_RULES_COLLECTION].delete_one({"_id": existing["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while deleting safety rule.") from exc

    logger.info("Deleted safety rule.", extra={"rule_id": rule_id})
    return "Safety rule deleted permanently."
