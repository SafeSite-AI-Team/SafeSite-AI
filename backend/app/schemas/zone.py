"""Pydantic schemas for polygon-based safety zone configuration endpoints."""

from __future__ import annotations

import math
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ZoneType


class ZonePoint(BaseModel):
    """2D polygon vertex (supports normalized 0..1 or pixel coordinates)."""

    model_config = ConfigDict(extra="forbid")

    x: float
    y: float

    @field_validator("x", "y")
    @classmethod
    def validate_finite_non_negative(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Coordinate values must be finite numbers.")
        if value < 0:
            raise ValueError("Coordinate values must be non-negative.")
        return value


def _validate_polygon_points(points: list[ZonePoint]) -> list[ZonePoint]:
    if len(points) < 3:
        raise ValueError("A polygon zone requires at least 3 vertices.")
    unique_vertices = {(p.x, p.y) for p in points}
    if len(unique_vertices) < 3:
        raise ValueError("A polygon zone requires at least 3 distinct vertices.")
    return points


class ZoneCreateRequest(BaseModel):
    """Payload to create a configurable safety zone associated with a camera."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(..., min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    zone_name: str = Field(..., min_length=2, max_length=120)
    camera_id: str = Field(..., min_length=2, max_length=64)
    zone_type: ZoneType
    description: str | None = Field(default=None, max_length=500)
    coordinates: list[ZonePoint] = Field(..., min_length=3, max_length=100)
    enabled: bool = True

    @field_validator("coordinates")
    @classmethod
    def check_polygon(cls, value: list[ZonePoint]) -> list[ZonePoint]:
        return _validate_polygon_points(value)


class ZoneUpdateRequest(BaseModel):
    """Payload for updating a safety zone configuration."""

    model_config = ConfigDict(extra="forbid")

    zone_name: str | None = Field(default=None, min_length=2, max_length=120)
    camera_id: str | None = Field(default=None, min_length=2, max_length=64)
    zone_type: ZoneType | None = None
    description: str | None = Field(default=None, max_length=500)
    coordinates: list[ZonePoint] | None = Field(default=None, min_length=3, max_length=100)
    enabled: bool | None = None

    @field_validator("coordinates")
    @classmethod
    def check_polygon(cls, value: list[ZonePoint] | None) -> list[ZonePoint] | None:
        if value is None:
            return None
        return _validate_polygon_points(value)


class ZoneStatusUpdateRequest(BaseModel):
    """Payload to enable or disable a safety zone."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool


class ZoneResponse(BaseModel):
    """Public representation of a configured safety zone."""

    model_config = ConfigDict(extra="ignore")

    id: str
    zone_id: str
    zone_name: str
    camera_id: str
    zone_type: ZoneType
    description: str | None = None
    coordinates: list[ZonePoint]
    enabled: bool
    created_at: datetime
    updated_at: datetime
