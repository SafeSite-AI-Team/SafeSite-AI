"""Shared MongoDB collection constants and ObjectId serialization helpers."""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from bson.errors import InvalidId

USERS_COLLECTION = "users"
CAMERAS_COLLECTION = "cameras"
ZONES_COLLECTION = "zones"
SAFETY_RULES_COLLECTION = "safety_rules"
REVOKED_TOKENS_COLLECTION = "revoked_tokens"
VIDEOS_COLLECTION = "videos"
DETECTIONS_COLLECTION = "detections"
INCIDENTS_COLLECTION = "incidents"
EVIDENCE_COLLECTION = "evidence"
DOCUMENTS_COLLECTION = "documents"
DOCUMENT_CHUNKS_COLLECTION = "document_chunks"
REPORTS_COLLECTION = "reports"
INCIDENT_EXPLANATIONS_COLLECTION = "incident_explanations"


def parse_object_id(raw_id: str) -> ObjectId:
    """Parse a hex string into a PyMongo ``ObjectId``.

    Raises ``ValueError`` if ``raw_id`` is not a valid 24-character hex ObjectId.
    """
    try:
        return ObjectId(raw_id)
    except (InvalidId, TypeError) as exc:
        raise ValueError(f"Invalid identifier format: {raw_id!r}") from exc


def serialize_id(value: Any) -> str:
    """Convert an ``ObjectId`` (or other ID value) into a JSON-safe string."""
    return str(value)


def normalize_email(email: str) -> str:
    """Canonicalize email addresses for case-insensitive uniqueness and lookup."""
    return email.strip().lower()
