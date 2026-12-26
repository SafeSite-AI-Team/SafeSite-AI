"""Camera management endpoints (configuration only; no CV processing in Phase 2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.dependencies import require_admin, require_supervisor_or_admin
from app.models.enums import CameraStatus, CameraType
from app.schemas.camera import (
    CameraAssignRequest,
    CameraCreateRequest,
    CameraProbeResponse,
    CameraResponse,
    CameraStatusUpdateRequest,
    CameraUpdateRequest,
)
from app.schemas.common import MessageResponse, PaginatedResponse
from app.services import camera_service

router = APIRouter(prefix="/cameras", tags=["Cameras"])


@router.post(
    "",
    response_model=CameraResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new camera (Admin only)",
)
async def create_camera(
    payload: CameraCreateRequest,
    _: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
) -> CameraResponse:
    return camera_service.create_camera(db, payload, settings)


@router.get(
    "",
    response_model=PaginatedResponse[CameraResponse],
    summary="List cameras (Admins see all; Supervisors see assigned cameras)",
)
async def list_cameras(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: CameraStatus | None = Query(default=None, alias="status"),
    camera_type: CameraType | None = Query(default=None),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> PaginatedResponse[CameraResponse]:
    return camera_service.list_cameras(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        status_filter=status_filter,
        camera_type=camera_type,
    )


@router.get(
    "/{camera_id}",
    response_model=CameraResponse,
    summary="Get camera details",
)
async def get_camera(
    camera_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> CameraResponse:
    return camera_service.get_camera(db, camera_id, current_user)


@router.patch(
    "/{camera_id}",
    response_model=CameraResponse,
    summary="Update camera configuration (Admin only)",
)
async def update_camera(
    camera_id: str,
    payload: CameraUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
) -> CameraResponse:
    return camera_service.update_camera(db, camera_id, payload, settings)


@router.put(
    "/{camera_id}/supervisors",
    response_model=CameraResponse,
    summary="Assign supervisors to a camera (Admin only)",
)
async def assign_supervisors(
    camera_id: str,
    payload: CameraAssignRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> CameraResponse:
    return camera_service.assign_camera_supervisors(db, camera_id, payload.supervisor_ids)


@router.patch(
    "/{camera_id}/status",
    response_model=CameraResponse,
    summary="Update camera status (Admin only)",
)
async def update_camera_status(
    camera_id: str,
    payload: CameraStatusUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> CameraResponse:
    return camera_service.update_camera_status(db, camera_id, payload.status)


@router.delete(
    "/{camera_id}",
    response_model=MessageResponse,
    summary="Deactivate or delete a camera (Admin only)",
)
async def delete_camera(
    camera_id: str,
    hard_delete: bool = Query(default=False),
    _: dict[str, Any] = Depends(require_admin),
    db: Database[Any] = Depends(get_database),
) -> MessageResponse:
    message = camera_service.delete_or_deactivate_camera(
        db,
        camera_id,
        hard_delete=hard_delete,
    )
    return MessageResponse(message=message)


@router.post(
    "/{camera_id}/probe",
    response_model=CameraProbeResponse,
    summary="Safely probe camera TCP reachability (no credentials logged, no recording)",
)
async def probe_camera(
    camera_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
) -> CameraProbeResponse:
    return camera_service.probe_camera_connection(db, camera_id, current_user, settings)
