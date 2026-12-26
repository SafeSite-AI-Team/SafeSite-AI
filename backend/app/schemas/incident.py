"""Pydantic schemas for incidents, detections, and captured evidence metadata."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    EvidenceMediaType,
    IncidentEventType,
    IncidentStatus,
    RuleSeverity,
)


class EvidenceResponse(BaseModel):
    """Metadata for a captured evidence image file (binary is stored on disk, not in Mongo)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    evidence_id: str
    incident_id: str
    video_id: str
    camera_id: str
    media_type: EvidenceMediaType
    size_bytes: int
    sha256: str
    width: int
    height: int
    frame_index: int
    timestamp_seconds: float
    captured_at: datetime
    created_at: datetime


class IncidentResponse(BaseModel):
    """Public representation of a validated safety incident."""

    model_config = ConfigDict(extra="ignore")

    id: str
    incident_id: str
    event_type: IncidentEventType
    status: IncidentStatus
    severity: RuleSeverity
    camera_id: str
    video_id: str
    zone_id: str | None = None
    rule_id: str
    rule_name: str
    track_id: int | None = None
    confidence: float
    frame_index: int
    timestamp_seconds: float
    timestamp: datetime
    bbox: dict[str, float]
    details: str
    evidence_id: str | None = None
    processing_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class IncidentStatusUpdateRequest(BaseModel):
    """Payload to update an incident's workflow status."""

    model_config = ConfigDict(extra="forbid")

    status: IncidentStatus
