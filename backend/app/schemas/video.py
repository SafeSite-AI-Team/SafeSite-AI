"""Pydantic schemas for video upload, metadata, processing, and CV model status."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import VideoStatus


class VideoMetadataSchema(BaseModel):
    """Technical metadata probed from an uploaded video via OpenCV."""

    width: int = Field(..., ge=0)
    height: int = Field(..., ge=0)
    fps: float = Field(..., ge=0.0)
    frame_count: int = Field(..., ge=0)
    duration_seconds: float | None = Field(default=None, ge=0.0)


class ProcessingSummarySchema(BaseModel):
    """Summary metrics recorded after a video processing run."""

    model_name: str
    tracker: str
    frame_interval: int
    sampled_frames: int
    detections_recorded: int
    incidents_created: int
    evidence_saved: int
    capabilities: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class VideoResponse(BaseModel):
    """Public metadata for an uploaded video (never exposes server filesystem paths)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    video_id: str
    camera_id: str
    original_filename: str
    content_type: str
    file_extension: str
    size_bytes: int
    sha256: str
    description: str | None = None
    status: VideoStatus
    uploaded_by: str
    metadata: VideoMetadataSchema | None = None
    processing_summary: ProcessingSummarySchema | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
    processed_at: datetime | None = None


class VideoProcessRequest(BaseModel):
    """Optional parameters for triggering video processing."""

    model_config = ConfigDict(extra="forbid")

    frame_interval: int | None = Field(default=None, ge=1, le=300)
    confidence_threshold: float | None = Field(default=None, ge=0.05, le=1.0)
    enable_tracking: bool = True
    max_frames: int | None = Field(default=None, ge=1, le=10000)


class VideoProcessResponse(BaseModel):
    """Result returned after executing (or attempting) video processing."""

    video: VideoResponse
    processing_summary: ProcessingSummarySchema


class ModelStatusResponse(BaseModel):
    """Truthful status of YOLO model weights, isolated worker, and runtime dependencies."""

    status: str
    configured: bool
    model_file: str | None = None
    weights_exist: bool
    ultralytics_installed: bool
    tracker: str
    confidence_threshold: float
    iou_threshold: float
    message: str
    worker_running: bool = False
    model_loaded: bool = False
    inference_available: bool = False
    model_architecture: str | None = None
    device: str | None = None
    class_names: list[str] | None = None
    supports_person: bool | None = None
    supports_helmet: bool | None = None
    supports_no_helmet: bool | None = None
    supports_vest: bool | None = None
    supports_no_vest: bool | None = None
    can_validate_helmet: bool | None = None
    can_validate_vest: bool | None = None
    last_error: str | None = None
