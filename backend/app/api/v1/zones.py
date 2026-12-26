"""Safety zone configuration endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.core.database import get_database
from app.core.dependencies import require_admin, require_supervisor_or_admin
from app.models.enums import ZoneType
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.zone import (
    ZoneCreateRequest,
    ZoneResponse,
    ZoneStatusUpdateRequest,
    ZoneUpdateRequest,
)
from app.services import zone_service

router = APIRouter(prefix="/zones", tags=["Safety Zones"])


@router.post(
    "",
    response_model=ZoneResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a safety zone (Admin only)",
)
async def create_zone(
    payload: ZoneCreateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> ZoneResponse:
    return zone_service.create_zone(db, payload)


@router.get(
    "",
    response_model=PaginatedResponse[ZoneResponse],
    summary="List safety zones (Supervisors see zones for assigned cameras)",
)
async def list_zones(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    camera_id: str | None = Query(default=None),
    zone_type: ZoneType | None = Query(default=None),
    enabled: bool | None = Query(default=None),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> PaginatedResponse[ZoneResponse]:
    return zone_service.list_zones(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        camera_id=camera_id,
        zone_type=zone_type,
        enabled=enabled,
    )


@router.get(
    "/{zone_id}",
    response_model=ZoneResponse,
    summary="Get safety zone details",
)
async def get_zone(
    zone_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> ZoneResponse:
    return zone_service.get_zone(db, zone_id, current_user)


@router.patch(
    "/{zone_id}",
    response_model=ZoneResponse,
    summary="Update a safety zone (Admin only)",
)
async def update_zone(
    zone_id: str,
    payload: ZoneUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> ZoneResponse:
    return zone_service.update_zone(db, zone_id, payload)


@router.patch(
    "/{zone_id}/status",
    response_model=ZoneResponse,
    summary="Enable or disable a safety zone (Admin only)",
)
async def set_zone_status(
    zone_id: str,
    payload: ZoneStatusUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> ZoneResponse:
    return zone_service.set_zone_enabled(db, zone_id, payload.enabled)


@router.delete(
    "/{zone_id}",
    response_model=MessageResponse,
    summary="Disable or delete a safety zone (Admin only)",
)
async def delete_zone(
    zone_id: str,
    hard_delete: bool = Query(default=False),
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> MessageResponse:
    message = zone_service.delete_or_deactivate_zone(
        db,
        zone_id,
        hard_delete=hard_delete,
    )
    return MessageResponse(message=message)
