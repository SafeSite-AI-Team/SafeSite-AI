"""Safety rules configuration endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.core.database import get_database
from app.core.dependencies import require_admin, require_supervisor_or_admin
from app.models.enums import RuleSeverity, RuleType
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.safety_rule import (
    SafetyRuleCreateRequest,
    SafetyRuleResponse,
    SafetyRuleStatusUpdateRequest,
    SafetyRuleUpdateRequest,
)
from app.services import safety_rule_service

router = APIRouter(prefix="/safety-rules", tags=["Safety Rules"])


@router.post(
    "",
    response_model=SafetyRuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a safety rule (Admin only)",
)
async def create_rule(
    payload: SafetyRuleCreateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> SafetyRuleResponse:
    return safety_rule_service.create_rule(db, payload)


@router.get(
    "",
    response_model=PaginatedResponse[SafetyRuleResponse],
    summary="List safety rules (Supervisors see enabled rules only)",
)
async def list_rules(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    rule_type: RuleType | None = Query(default=None),
    severity: RuleSeverity | None = Query(default=None),
    enabled: bool | None = Query(default=None),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> PaginatedResponse[SafetyRuleResponse]:
    return safety_rule_service.list_rules(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        rule_type=rule_type,
        severity=severity,
        enabled=enabled,
    )


@router.get(
    "/{rule_id}",
    response_model=SafetyRuleResponse,
    summary="Get safety rule details",
)
async def get_rule(
    rule_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> SafetyRuleResponse:
    return safety_rule_service.get_rule(db, rule_id, current_user)


@router.patch(
    "/{rule_id}",
    response_model=SafetyRuleResponse,
    summary="Update a safety rule (Admin only)",
)
async def update_rule(
    rule_id: str,
    payload: SafetyRuleUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> SafetyRuleResponse:
    return safety_rule_service.update_rule(db, rule_id, payload)


@router.patch(
    "/{rule_id}/status",
    response_model=SafetyRuleResponse,
    summary="Enable or disable a safety rule (Admin only)",
)
async def set_rule_status(
    rule_id: str,
    payload: SafetyRuleStatusUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> SafetyRuleResponse:
    return safety_rule_service.set_rule_enabled(db, rule_id, payload.enabled)


@router.delete(
    "/{rule_id}",
    response_model=MessageResponse,
    summary="Disable or delete a safety rule (Admin only)",
)
async def delete_rule(
    rule_id: str,
    hard_delete: bool = Query(default=False),
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> MessageResponse:
    message = safety_rule_service.delete_rule(db, rule_id, hard_delete=hard_delete)
    return MessageResponse(message=message)
