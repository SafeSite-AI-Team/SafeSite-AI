"""Pydantic schemas for safety rule configuration endpoints."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import RuleSeverity, RuleType


class SafetyRuleCreateRequest(BaseModel):
    """Payload to create a configurable safety rule."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str = Field(..., min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    rule_name: str = Field(..., min_length=2, max_length=120)
    rule_type: RuleType
    description: str | None = Field(default=None, max_length=500)
    severity: RuleSeverity = RuleSeverity.MEDIUM
    enabled: bool = True
    camera_ids: list[str] = Field(default_factory=list)
    zone_ids: list[str] = Field(default_factory=list)


class SafetyRuleUpdateRequest(BaseModel):
    """Payload to update an existing safety rule configuration."""

    model_config = ConfigDict(extra="forbid")

    rule_name: str | None = Field(default=None, min_length=2, max_length=120)
    rule_type: RuleType | None = None
    description: str | None = Field(default=None, max_length=500)
    severity: RuleSeverity | None = None
    enabled: bool | None = None
    camera_ids: list[str] | None = None
    zone_ids: list[str] | None = None


class SafetyRuleStatusUpdateRequest(BaseModel):
    """Payload to enable or disable a safety rule."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool


class SafetyRuleResponse(BaseModel):
    """Public representation of a configured safety rule."""

    model_config = ConfigDict(extra="ignore")

    id: str
    rule_id: str
    rule_name: str
    rule_type: RuleType
    description: str | None = None
    severity: RuleSeverity
    enabled: bool
    camera_ids: list[str] = Field(default_factory=list)
    zone_ids: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
