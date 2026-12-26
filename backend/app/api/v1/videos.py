"""Video upload, metadata, processing, and YOLO model status endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from pymongo.database import Database

from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.dependencies import require_supervisor_or_admin
from app.models.enums import VideoStatus
from app.schemas.common import PaginatedResponse
from app.schemas.video import (
    ModelStatusResponse,
    VideoProcessRequest,
    VideoProcessResponse,
    VideoResponse,
)
from app.services import video_service
from app.vision.detector import ObjectDetector, inspect_model_status
from app.workers.manager import worker_manager

router = APIRouter(prefix="/videos", tags=["Videos & Vision"])


def get_object_detector(settings: Settings = Depends(get_settings)) -> ObjectDetector | None:
    """Dependency hook allowing tests to inject fake detectors cleanly."""
    return None


@router.get(
    "/model-status",
    response_model=ModelStatusResponse,
    summary="Inspect YOLO model configuration and readiness",
    description=(
        "Reports truthfully whether YOLO_MODEL_PATH is configured, weights exist on disk, "
        "and Ultralytics is installed."
    ),
)
async def get_model_status(
    _: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
) -> ModelStatusResponse:
    return ModelStatusResponse(
        **inspect_model_status(settings, worker_status=worker_manager.peek_vision_status())
    )


@router.post(
    "/upload",
    response_model=VideoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a site video for safety processing",
)
async def upload_video(
    camera_id: str = Form(..., min_length=2, max_length=64),
    description: str | None = Form(default=None, max_length=500),
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
) -> VideoResponse:
    return await video_service.save_uploaded_video(
        db,
        file=file,
        camera_id=camera_id,
        description=description,
        current_user=current_user,
        settings=settings,
    )


@router.get(
    "",
    response_model=PaginatedResponse[VideoResponse],
    summary="List uploaded videos scoped to authorized cameras",
)
async def list_videos(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    camera_id: str | None = Query(default=None),
    status_filter: VideoStatus | None = Query(default=None, alias="status"),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> PaginatedResponse[VideoResponse]:
    return video_service.list_videos(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        camera_id=camera_id,
        status_filter=status_filter,
    )


@router.get(
    "/{video_id}",
    response_model=VideoResponse,
    summary="Get uploaded video metadata and processing status",
)
async def get_video(
    video_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> VideoResponse:
    return video_service.get_video(db, video_id, current_user)


@router.post(
    "/{video_id}/process",
    response_model=VideoProcessResponse,
    summary="Run computer vision processing on an uploaded video",
    description=(
        "Streams frames with OpenCV, executes YOLO + ByteTrack detection when configured, "
        "validates PPE/zones against active MongoDB rules, and captures evidence frames. "
        "Returns HTTP 503 if YOLO_MODEL_PATH or Ultralytics is unavailable."
    ),
)
async def process_video(
    video_id: str,
    options: VideoProcessRequest = VideoProcessRequest(),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    detector: ObjectDetector | None = Depends(get_object_detector),
) -> VideoProcessResponse:
    return video_service.process_video(
        db,
        video_id=video_id,
        options=options,
        current_user=current_user,
        settings=settings,
        detector=detector,
        vision_worker=None if detector is not None else worker_manager.get_vision_client(settings),
    )
