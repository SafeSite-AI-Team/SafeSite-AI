"""Pydantic schemas for camera management endpoints."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CameraStatus, CameraType


def _validate_stream_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return ""
    parsed = urlsplit(cleaned)
    if parsed.scheme and parsed.scheme.lower() not in {"rtsp", "rtsps", "http", "https", "file"}:
        raise ValueError(
            "stream_url scheme must be one of: rtsp, rtsps, http, https, file (or omit for webcam)."
        )
    return cleaned


class CameraCreateRequest(BaseModel):
    """Payload to register a new camera (credentials encrypted and redacted)."""

    model_config = ConfigDict(extra="forbid")

    camera_id: str = Field(..., min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    camera_name: str = Field(..., min_length=2, max_length=120)
    location: str = Field(..., min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    camera_type: CameraType = CameraType.RTSP
    stream_url: str | None = Field(default=None, max_length=1000)
    status: CameraStatus = CameraStatus.UNKNOWN
    assigned_supervisor_ids: list[str] = Field(default_factory=list)

    @field_validator("stream_url")
    @classmethod
    def check_stream_url(cls, value: str | None) -> str | None:
        return _validate_stream_url(value)


class CameraUpdateRequest(BaseModel):
    """Payload for updating camera metadata or stream URL."""

    model_config = ConfigDict(extra="forbid")

    camera_name: str | None = Field(default=None, min_length=2, max_length=120)
    location: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    camera_type: CameraType | None = None
    stream_url: str | None = Field(default=None, max_length=1000)

    @field_validator("stream_url")
    @classmethod
    def check_stream_url(cls, value: str | None) -> str | None:
        return _validate_stream_url(value)


class CameraAssignRequest(BaseModel):
    """Payload to replace supervisor assignments for a camera."""

    model_config = ConfigDict(extra="forbid")

    supervisor_ids: list[str] = Field(default_factory=list)


class CameraStatusUpdateRequest(BaseModel):
    """Payload to update a camera's operational status."""

    model_config = ConfigDict(extra="forbid")

    status: CameraStatus


class CameraResponse(BaseModel):
    """Safe camera representation (never exposes encrypted or raw stream credentials)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    camera_id: str
    camera_name: str
    location: str
    description: str | None = None
    camera_type: CameraType
    stream_url: str | None = None
    has_stream_credentials: bool = False
    status: CameraStatus
    assigned_supervisor_ids: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CameraProbeResponse(BaseModel):
    """Non-destructive TCP connectivity diagnostic result (never exposes credentials)."""

    camera_id: str
    camera_type: CameraType
    probe_status: str
    reachable: bool
    latency_ms: float | None = None
    stream_auth_verified: bool = False
    video_frames_verified: bool = False
    note: str
    checked_at: datetime
