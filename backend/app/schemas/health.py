"""Response schemas for root and health-check endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RootResponse(BaseModel):
    """Basic service metadata returned by ``GET /``."""

    service: str = Field(..., examples=["SafeSite AI"])
    version: str = Field(..., examples=["0.1.0"])
    environment: str = Field(..., examples=["development"])
    status: Literal["running"] = "running"
    api_v1_prefix: str = Field(..., examples=["/api/v1"])
    docs_url: str | None = Field(default=None, examples=["/docs"])


class HealthResponse(BaseModel):
    """Service liveness response returned by ``GET /health`` and ``GET /api/v1/health``."""

    status: Literal["healthy"] = "healthy"
    service: str
    version: str
    environment: str
    timestamp: datetime
    database_status: Literal["connected", "disconnected", "unconfigured"]
    storage: dict[str, bool]


class DatabaseHealthResponse(BaseModel):
    """Live MongoDB Atlas connectivity check returned by ``GET /api/v1/health/db``."""

    status: Literal["connected", "disconnected", "unconfigured"]
    database: str
    timestamp: datetime
    latency_ms: float | None = None
    error: str | None = None
