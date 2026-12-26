"""Idempotent MongoDB collection and index initialization service.

Prepares the ``safesite_ai`` database structure without inserting any fake or
seed domain documents. Safe to execute repeatedly on every startup.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import CollectionInvalid

logger = logging.getLogger(__name__)

REQUIRED_COLLECTIONS: tuple[str, ...] = (
    "users",
    "cameras",
    "zones",
    "safety_rules",
    "incidents",
    "detections",
    "evidence",
    "notifications",
    "reviews",
    "documents",
    "document_chunks",
    "reports",
)

AUTH_SUPPORT_COLLECTIONS: tuple[str, ...] = ("revoked_tokens",)
VISION_SUPPORT_COLLECTIONS: tuple[str, ...] = ("videos",)
AI_SUPPORT_COLLECTIONS: tuple[str, ...] = ("incident_explanations",)


@dataclass(frozen=True, slots=True)
class IndexSpec:
    """Specification for a single MongoDB index."""

    name: str
    keys: list[tuple[str, int]]
    unique: bool = False
    expire_after_seconds: int | None = None


COLLECTION_INDEXES: dict[str, tuple[IndexSpec, ...]] = {
    "users": (
        IndexSpec(name="uq_users_email", keys=[("email", ASCENDING)], unique=True),
        IndexSpec(name="idx_users_role", keys=[("role", ASCENDING)]),
        IndexSpec(name="idx_users_is_active", keys=[("is_active", ASCENDING)]),
    ),
    "cameras": (
        IndexSpec(name="uq_cameras_camera_id", keys=[("camera_id", ASCENDING)], unique=True),
        IndexSpec(name="idx_cameras_status", keys=[("status", ASCENDING)]),
        IndexSpec(
            name="idx_cameras_assigned_supervisor_ids",
            keys=[("assigned_supervisor_ids", ASCENDING)],
        ),
    ),
    "zones": (
        IndexSpec(name="uq_zones_zone_id", keys=[("zone_id", ASCENDING)], unique=True),
        IndexSpec(name="idx_zones_camera_id", keys=[("camera_id", ASCENDING)]),
        IndexSpec(name="idx_zones_zone_type", keys=[("zone_type", ASCENDING)]),
        IndexSpec(name="idx_zones_enabled", keys=[("enabled", ASCENDING)]),
    ),
    "safety_rules": (
        IndexSpec(name="uq_safety_rules_rule_id", keys=[("rule_id", ASCENDING)], unique=True),
        IndexSpec(name="idx_safety_rules_enabled", keys=[("enabled", ASCENDING)]),
        IndexSpec(name="idx_safety_rules_rule_type", keys=[("rule_type", ASCENDING)]),
        IndexSpec(name="idx_safety_rules_severity", keys=[("severity", ASCENDING)]),
    ),
    "incidents": (
        IndexSpec(name="idx_incidents_timestamp", keys=[("timestamp", DESCENDING)]),
        IndexSpec(name="idx_incidents_event_type", keys=[("event_type", ASCENDING)]),
        IndexSpec(name="idx_incidents_camera_id", keys=[("camera_id", ASCENDING)]),
        IndexSpec(name="idx_incidents_status", keys=[("status", ASCENDING)]),
    ),
    "detections": (
        IndexSpec(
            name="idx_detections_camera_timestamp",
            keys=[("camera_id", ASCENDING), ("timestamp", DESCENDING)],
        ),
    ),
    "evidence": (IndexSpec(name="idx_evidence_incident_id", keys=[("incident_id", ASCENDING)]),),
    "notifications": (
        IndexSpec(
            name="idx_notifications_recipient_created_at",
            keys=[("recipient_id", ASCENDING), ("created_at", DESCENDING)],
        ),
        IndexSpec(name="idx_notifications_read", keys=[("read", ASCENDING)]),
    ),
    "reviews": (IndexSpec(name="idx_reviews_incident_id", keys=[("incident_id", ASCENDING)]),),
    "documents": (
        IndexSpec(name="uq_documents_document_id", keys=[("document_id", ASCENDING)], unique=True),
    ),
    "document_chunks": (
        IndexSpec(name="idx_document_chunks_document_id", keys=[("document_id", ASCENDING)]),
    ),
    "reports": (IndexSpec(name="idx_reports_created_at", keys=[("created_at", DESCENDING)]),),
}

AUTH_COLLECTION_INDEXES: dict[str, tuple[IndexSpec, ...]] = {
    "revoked_tokens": (
        IndexSpec(name="uq_revoked_tokens_jti", keys=[("jti", ASCENDING)], unique=True),
        IndexSpec(
            name="ttl_revoked_tokens_expires_at",
            keys=[("expires_at", ASCENDING)],
            expire_after_seconds=0,
        ),
    ),
}

VISION_COLLECTION_INDEXES: dict[str, tuple[IndexSpec, ...]] = {
    "videos": (
        IndexSpec(name="uq_videos_video_id", keys=[("video_id", ASCENDING)], unique=True),
        IndexSpec(name="idx_videos_camera_id", keys=[("camera_id", ASCENDING)]),
        IndexSpec(name="idx_videos_status", keys=[("status", ASCENDING)]),
        IndexSpec(name="idx_videos_created_at", keys=[("created_at", DESCENDING)]),
    ),
    "detections": (
        IndexSpec(
            name="idx_detections_video_frame",
            keys=[("video_id", ASCENDING), ("frame_index", ASCENDING)],
        ),
    ),
    "incidents": (
        IndexSpec(name="idx_incidents_video_id", keys=[("video_id", ASCENDING)]),
        IndexSpec(name="idx_incidents_dedup_key", keys=[("dedup_key", ASCENDING)]),
    ),
}

AI_RAG_COLLECTION_INDEXES: dict[str, tuple[IndexSpec, ...]] = {
    "documents": (
        IndexSpec(name="idx_documents_status", keys=[("status", ASCENDING)]),
        IndexSpec(name="idx_documents_access_scope", keys=[("access_scope", ASCENDING)]),
        IndexSpec(name="idx_documents_created_at", keys=[("created_at", DESCENDING)]),
    ),
    "document_chunks": (
        IndexSpec(name="uq_document_chunks_chunk_id", keys=[("chunk_id", ASCENDING)], unique=True),
        IndexSpec(name="idx_document_chunks_vector_id", keys=[("vector_id", ASCENDING)]),
    ),
    "reports": (
        IndexSpec(name="uq_reports_report_id", keys=[("report_id", ASCENDING)], unique=True),
        IndexSpec(name="idx_reports_period_start", keys=[("period_start", DESCENDING)]),
    ),
    "incident_explanations": (
        IndexSpec(
            name="uq_incident_explanations_incident_id",
            keys=[("incident_id", ASCENDING)],
            unique=True,
        ),
        IndexSpec(
            name="idx_incident_explanations_generated_at", keys=[("generated_at", DESCENDING)]
        ),
    ),
}


@dataclass(slots=True)
class DatabaseInitResult:
    """Summary returned by ``initialize_database``."""

    database: str
    collections_created: list[str] = field(default_factory=list)
    collections_existing: list[str] = field(default_factory=list)
    indexes_ensured: dict[str, list[str]] = field(default_factory=dict)


def initialize_database(database: Database[Any]) -> DatabaseInitResult:
    """Idempotently ensure all required collections and indexes exist.

    Does NOT insert any sample, fake, or seed documents.
    """
    existing = set(database.list_collection_names())
    result = DatabaseInitResult(database=database.name)

    for collection_name in REQUIRED_COLLECTIONS:
        if collection_name in existing:
            result.collections_existing.append(collection_name)
        else:
            try:
                database.create_collection(collection_name)
                result.collections_created.append(collection_name)
            except CollectionInvalid:
                # Created concurrently by another worker; safe to treat as existing.
                result.collections_existing.append(collection_name)

        index_specs = COLLECTION_INDEXES.get(collection_name, ())
        ensured_names: list[str] = []
        collection = database[collection_name]
        for spec in index_specs:
            kwargs: dict[str, Any] = {"name": spec.name, "unique": spec.unique}
            if spec.expire_after_seconds is not None:
                kwargs["expireAfterSeconds"] = spec.expire_after_seconds
            index_name = collection.create_index(spec.keys, **kwargs)
            ensured_names.append(index_name)
        result.indexes_ensured[collection_name] = ensured_names

    logger.info(
        "MongoDB collections and indexes initialized.",
        extra={
            "database": result.database,
            "collections_created_count": len(result.collections_created),
            "collections_existing_count": len(result.collections_existing),
            "indexes_ensured_count": sum(len(v) for v in result.indexes_ensured.values()),
        },
    )
    return result


def ensure_auth_indexes(database: Database[Any]) -> dict[str, list[str]]:
    """Idempotently ensure auth support collections (e.g., ``revoked_tokens``) and TTL indexes."""
    existing = set(database.list_collection_names())
    ensured: dict[str, list[str]] = {}

    for collection_name in AUTH_SUPPORT_COLLECTIONS:
        if collection_name not in existing:
            try:
                database.create_collection(collection_name)
            except CollectionInvalid:
                pass

        collection = database[collection_name]
        names: list[str] = []
        for spec in AUTH_COLLECTION_INDEXES.get(collection_name, ()):
            kwargs: dict[str, Any] = {"name": spec.name, "unique": spec.unique}
            if spec.expire_after_seconds is not None:
                kwargs["expireAfterSeconds"] = spec.expire_after_seconds
            names.append(collection.create_index(spec.keys, **kwargs))
        ensured[collection_name] = names

    logger.info(
        "Auth support collections and indexes ensured.",
        extra={"database": database.name, "collections": list(AUTH_SUPPORT_COLLECTIONS)},
    )
    return ensured


def ensure_vision_indexes(database: Database[Any]) -> dict[str, list[str]]:
    """Idempotently ensure Phase 3 video collection and vision query indexes."""
    existing = set(database.list_collection_names())
    ensured: dict[str, list[str]] = {}

    for collection_name in VISION_SUPPORT_COLLECTIONS:
        if collection_name not in existing:
            try:
                database.create_collection(collection_name)
            except CollectionInvalid:
                pass

    for collection_name, specs in VISION_COLLECTION_INDEXES.items():
        collection = database[collection_name]
        names: list[str] = []
        for spec in specs:
            names.append(collection.create_index(spec.keys, name=spec.name, unique=spec.unique))
        ensured[collection_name] = names

    logger.info(
        "Vision collections and indexes ensured.",
        extra={"database": database.name, "collections": list(VISION_COLLECTION_INDEXES.keys())},
    )
    return ensured


def ensure_ai_rag_indexes(database: Database[Any]) -> dict[str, list[str]]:
    """Idempotently ensure Phase 4 AI/RAG/report collections and indexes."""
    existing = set(database.list_collection_names())
    ensured: dict[str, list[str]] = {}

    for collection_name in AI_SUPPORT_COLLECTIONS:
        if collection_name not in existing:
            try:
                database.create_collection(collection_name)
            except CollectionInvalid:
                pass

    for collection_name, specs in AI_RAG_COLLECTION_INDEXES.items():
        collection = database[collection_name]
        names: list[str] = []
        for spec in specs:
            names.append(collection.create_index(spec.keys, name=spec.name, unique=spec.unique))
        ensured[collection_name] = names

    logger.info(
        "AI/RAG collections and indexes ensured.",
        extra={"database": database.name, "collections": list(AI_RAG_COLLECTION_INDEXES.keys())},
    )
    return ensured
