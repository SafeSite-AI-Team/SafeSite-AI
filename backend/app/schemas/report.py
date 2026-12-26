"""Pydantic schemas for deterministic + AI-assisted daily and weekly safety reports."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ReportPeriod


class ReportGenerateRequest(BaseModel):
    """Optional parameters for generating a daily or weekly safety report."""

    model_config = ConfigDict(extra="forbid")

    target_date: date | None = None
    camera_id: str | None = Field(default=None, min_length=2, max_length=64)
    include_ai_narrative: bool = True


class ReportStatisticsSchema(BaseModel):
    """Verified deterministic statistics computed directly from MongoDB."""

    total_incidents: int
    by_event_type: dict[str, int] = Field(default_factory=dict)
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_camera: dict[str, int] = Field(default_factory=dict)
    by_status: dict[str, int] = Field(default_factory=dict)
    repeated_patterns: list[dict[str, Any]] = Field(default_factory=list)
    data_notes: list[str] = Field(default_factory=list)


class ReportResponse(BaseModel):
    """Metadata and content for a generated safety report (no internal file paths)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    report_id: str
    period: ReportPeriod
    period_start: datetime
    period_end: datetime
    camera_scope: str | None = None
    statistics: ReportStatisticsSchema
    narrative: str | None = None
    narrative_status: str
    narrative_warning: str | None = None
    model: str | None = None
    generated_by: str
    created_at: datetime
