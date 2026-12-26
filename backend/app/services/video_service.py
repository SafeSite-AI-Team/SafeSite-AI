"""Video upload, validation, metadata, and Phase 3 computer vision processing service."""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.core.dependencies import ensure_camera_access, is_admin
from app.core.exceptions import (
    BadRequestError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.models.common import (
    CAMERAS_COLLECTION,
    DETECTIONS_COLLECTION,
    EVIDENCE_COLLECTION,
    INCIDENTS_COLLECTION,
    SAFETY_RULES_COLLECTION,
    VIDEOS_COLLECTION,
    ZONES_COLLECTION,
    serialize_id,
)
from app.models.enums import IncidentStatus, VideoStatus
from app.safety.ppe_validator import evaluate_worker_ppe
from app.safety.rule_engine import TemporalIncidentValidator, evaluate_frame_rules
from app.safety.zone_geometry import evaluate_worker_zones
from app.schemas.common import PaginatedResponse
from app.schemas.video import (
    ProcessingSummarySchema,
    VideoMetadataSchema,
    VideoProcessRequest,
    VideoProcessResponse,
    VideoResponse,
)
from app.services.pagination import build_paginated_response
from app.utils import utc_now
from app.vision.detector import (
    PERSON_LABELS,
    ModelLoadError,
    ModelNotConfiguredError,
    ObjectDetector,
    _label_matches,
)
from app.vision.evidence_store import save_evidence_frame
from app.vision.schemas import BoundingBox, DetectedObject, ModelCapabilities
from app.vision.tracker import TrackStateManager
from app.vision.video_reader import (
    VideoReadError,
    _import_cv2,
    iter_sampled_frames,
    probe_video_metadata,
)
from app.workers.clients import VisionWorkerClient, WorkerClientError

logger = logging.getLogger(__name__)

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_ALLOWED_CONTENT_TYPES = frozenset(
    {
        "video/mp4",
        "video/x-msvideo",
        "video/avi",
        "video/quicktime",
        "video/x-matroska",
        "video/webm",
        "application/octet-stream",
    }
)
_UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming chunks


def sanitize_display_filename(raw_name: str | None) -> str:
    """Strip directory components and unsafe characters for display-only metadata."""
    if not raw_name:
        return "video"
    # Normalize both Windows and POSIX separators before taking the basename.
    base = raw_name.replace("\\", "/").split("/")[-1].strip()
    base = base.replace("\x00", "")
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned[:180] or "video"


def resolve_safe_upload_path(upload_dir: Path, stored_filename: str) -> Path:
    """Resolve a stored video filename strictly inside ``upload_dir``."""
    base = upload_dir.resolve()
    target = (base / stored_filename).resolve()
    if base not in target.parents and target != base:
        raise BadRequestError(message="Invalid stored video path.")
    return target


def validate_video_upload(
    *,
    filename: str | None,
    content_type: str | None,
    settings: Settings,
) -> tuple[str, str, str]:
    """Validate extension and content type, returning ``(safe_name, ext, mime)``."""
    safe_name = sanitize_display_filename(filename)
    ext = Path(safe_name).suffix.lower()
    allowed_exts = {item.lower() for item in settings.video_allowed_extensions}
    if not ext or ext not in allowed_exts:
        raise BadRequestError(
            message=f"Unsupported video file extension '{ext or 'none'}'.",
            detail={"allowed_extensions": sorted(allowed_exts)},
        )

    mime = (content_type or "").split(";")[0].strip().lower()
    if mime and mime not in _ALLOWED_CONTENT_TYPES:
        raise BadRequestError(
            message=f"Unsupported video content type '{mime}'.",
            detail={"allowed_content_types": sorted(_ALLOWED_CONTENT_TYPES)},
        )
    return safe_name, ext, mime or "application/octet-stream"


def serialize_video(doc: dict[str, Any]) -> VideoResponse:
    """Convert a MongoDB video document into ``VideoResponse`` without server paths."""
    metadata_doc = doc.get("metadata")
    summary_doc = doc.get("processing_summary")
    return VideoResponse(
        id=serialize_id(doc["_id"]),
        video_id=doc["video_id"],
        camera_id=doc["camera_id"],
        original_filename=doc["original_filename"],
        content_type=doc["content_type"],
        file_extension=doc["file_extension"],
        size_bytes=int(doc["size_bytes"]),
        sha256=doc["sha256"],
        description=doc.get("description"),
        status=VideoStatus(doc.get("status", VideoStatus.UPLOADED.value)),
        uploaded_by=doc["uploaded_by"],
        metadata=VideoMetadataSchema(**metadata_doc) if metadata_doc else None,
        processing_summary=ProcessingSummarySchema(**summary_doc) if summary_doc else None,
        error_message=doc.get("error_message"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
        processed_at=doc.get("processed_at"),
    )


def _get_camera_and_authorize(
    db: Database[Any],
    camera_id: str,
    current_user: dict[str, Any],
) -> dict[str, Any]:
    try:
        camera = db[CAMERAS_COLLECTION].find_one({"camera_id": camera_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while validating camera.") from exc

    if camera is None:
        raise NotFoundError(message=f"Camera '{camera_id}' not found.")
    ensure_camera_access(camera, current_user)
    return camera


def _get_video_doc(db: Database[Any], video_id: str) -> dict[str, Any]:
    try:
        doc = db[VIDEOS_COLLECTION].find_one({"video_id": video_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching video.") from exc

    if doc is None:
        raise NotFoundError(message=f"Video '{video_id}' not found.")
    return doc


def _authorized_camera_ids(db: Database[Any], current_user: dict[str, Any]) -> list[str]:
    user_id = serialize_id(current_user["_id"])
    try:
        docs = db[CAMERAS_COLLECTION].find(
            {"assigned_supervisor_ids": user_id},
            {"camera_id": 1},
        )
        return [doc["camera_id"] for doc in docs]
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while resolving authorized cameras."
        ) from exc


async def save_uploaded_video(
    db: Database[Any],
    *,
    file: UploadFile,
    camera_id: str,
    description: str | None,
    current_user: dict[str, Any],
    settings: Settings,
) -> VideoResponse:
    """Validate, stream-save, probe with OpenCV, and record video metadata in MongoDB."""
    clean_camera_id = camera_id.strip()
    _get_camera_and_authorize(db, clean_camera_id, current_user)

    safe_name, ext, mime = validate_video_upload(
        filename=file.filename,
        content_type=file.content_type,
        settings=settings,
    )

    settings.ensure_storage_dirs()
    video_id = f"vid_{uuid.uuid4().hex}"
    stored_filename = f"{video_id}{ext}"
    target_path = resolve_safe_upload_path(settings.upload_dir, stored_filename)

    hasher = hashlib.sha256()
    total_bytes = 0
    max_bytes = settings.video_max_upload_bytes

    try:
        with target_path.open("wb") as handle:
            while True:
                chunk = await file.read(_UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise BadRequestError(
                        message=(
                            "Video exceeds maximum upload size of "
                            f"{settings.video_max_upload_mb} MB."
                        )
                    )
                hasher.update(chunk)
                handle.write(chunk)

        if total_bytes == 0:
            raise BadRequestError(message="Uploaded video file is empty.")

        metadata = probe_video_metadata(target_path)
    except (BadRequestError, VideoReadError) as exc:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        if isinstance(exc, VideoReadError):
            raise BadRequestError(message=f"Invalid or unreadable video file: {exc}") from exc
        raise
    except Exception:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise

    now = utc_now()
    document: dict[str, Any] = {
        "video_id": video_id,
        "camera_id": clean_camera_id,
        "original_filename": safe_name,
        "stored_filename": stored_filename,
        "content_type": mime,
        "file_extension": ext,
        "size_bytes": total_bytes,
        "sha256": hasher.hexdigest(),
        "description": description.strip() if description else None,
        "status": VideoStatus.UPLOADED.value,
        "uploaded_by": serialize_id(current_user["_id"]),
        "metadata": {
            "width": metadata.width,
            "height": metadata.height,
            "fps": metadata.fps,
            "frame_count": metadata.frame_count,
            "duration_seconds": metadata.duration_seconds,
        },
        "processing_summary": None,
        "error_message": None,
        "created_at": now,
        "updated_at": now,
        "processed_at": None,
    }

    try:
        result = db[VIDEOS_COLLECTION].insert_one(document)
    except PyMongoError as exc:
        target_path.unlink(missing_ok=True)
        raise ServiceUnavailableError(
            message="Database error while saving video metadata."
        ) from exc

    document["_id"] = result.inserted_id
    logger.info(
        "Uploaded video.",
        extra={"video_id": video_id, "camera_id": clean_camera_id, "size_bytes": total_bytes},
    )
    return serialize_video(document)


def list_videos(
    db: Database[Any],
    *,
    current_user: dict[str, Any],
    page: int = 1,
    page_size: int = 20,
    camera_id: str | None = None,
    status_filter: VideoStatus | None = None,
) -> PaginatedResponse[VideoResponse]:
    """List uploaded videos scoped by camera authorization."""
    query: dict[str, Any] = {}
    if not is_admin(current_user):
        allowed = _authorized_camera_ids(db, current_user)
        if camera_id is not None:
            if camera_id not in allowed:
                return build_paginated_response(items=[], total=0, page=page, page_size=page_size)
            query["camera_id"] = camera_id
        else:
            query["camera_id"] = {"$in": allowed}
    elif camera_id is not None:
        query["camera_id"] = camera_id

    if status_filter is not None:
        query["status"] = status_filter.value

    skip = (page - 1) * page_size
    try:
        collection = db[VIDEOS_COLLECTION]
        total = collection.count_documents(query)
        cursor = collection.find(query).sort("created_at", DESCENDING).skip(skip).limit(page_size)
        items = [serialize_video(doc) for doc in cursor]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing videos.") from exc

    return build_paginated_response(items=items, total=total, page=page, page_size=page_size)


def get_video(
    db: Database[Any],
    video_id: str,
    current_user: dict[str, Any],
) -> VideoResponse:
    """Retrieve metadata for a single video after checking camera authorization."""
    doc = _get_video_doc(db, video_id)
    _get_camera_and_authorize(db, doc["camera_id"], current_user)
    return serialize_video(doc)


def _read_single_video_frame(video_path: Path, frame_index: int) -> Any | None:
    """Seek and read a single frame via OpenCV solely for confirmed-incident evidence."""
    cv2 = _import_cv2()
    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            return None
        cap.set(cv2.CAP_PROP_POS_FRAMES, float(frame_index))
        ok, frame = cap.read()
        return frame if ok and frame is not None else None
    finally:
        cap.release()


def _deserialize_worker_detections(raw_list: list[dict[str, Any]]) -> list[DetectedObject]:
    """Validate and convert structured detections returned by the isolated vision worker."""
    out: list[DetectedObject] = []
    for item in raw_list:
        bbox_raw = item.get("bbox") or {}
        out.append(
            DetectedObject(
                class_id=int(item["class_id"]),
                class_name=str(item["class_name"]),
                confidence=float(item["confidence"]),
                bbox=BoundingBox(
                    x1=float(bbox_raw["x1"]),
                    y1=float(bbox_raw["y1"]),
                    x2=float(bbox_raw["x2"]),
                    y2=float(bbox_raw["y2"]),
                ),
                track_id=int(item["track_id"]) if item.get("track_id") is not None else None,
            )
        )
    return out


def _persist_worker_failure(db: Database[Any], video_oid: Any, message: str) -> None:
    try:
        db[VIDEOS_COLLECTION].update_one(
            {"_id": video_oid},
            {
                "$set": {
                    "status": VideoStatus.FAILED.value,
                    "error_message": message[:500],
                    "updated_at": utc_now(),
                }
            },
        )
    except PyMongoError:
        pass


def process_video(
    db: Database[Any],
    *,
    video_id: str,
    options: VideoProcessRequest,
    current_user: dict[str, Any],
    settings: Settings,
    detector: ObjectDetector | None = None,
    vision_worker: VisionWorkerClient | None = None,
) -> VideoProcessResponse:
    """Run OpenCV + isolated YOLO/ByteTrack worker + PPE/Zone/Rule validation on a video."""
    from datetime import timedelta  # noqa: PLC0415

    video_doc = _get_video_doc(db, video_id)
    camera_id = video_doc["camera_id"]
    _get_camera_and_authorize(db, camera_id, current_user)

    video_path = resolve_safe_upload_path(settings.upload_dir, video_doc["stored_filename"])
    if not video_path.is_file():
        raise NotFoundError(message="Stored video file is missing from server storage.")

    frame_interval = options.frame_interval or settings.video_frame_interval
    confidence_thr = options.confidence_threshold or settings.yolo_confidence_threshold
    base_timestamp = video_doc.get("created_at") or utc_now()

    # Pre-check unconfigured/missing weights when using the isolated worker (never spawns/fakes).
    if detector is None:
        if not settings.yolo_model_configured:
            msg = (
                "YOLO_MODEL_PATH is not configured. "
                "Set it in backend/.env to a valid .pt weights file."
            )
            _persist_worker_failure(db, video_doc["_id"], msg)
            raise ServiceUnavailableError(
                message="Object detection model is unavailable.", detail=msg
            )
        model_file = Path(settings.yolo_model_path.strip())
        if not model_file.is_file():
            msg = f"Configured YOLO model file not found: {model_file.name}"
            _persist_worker_failure(db, video_doc["_id"], msg)
            raise ServiceUnavailableError(
                message="Object detection model is unavailable.", detail=msg
            )
        if vision_worker is None:
            msg = "Isolated vision worker is unavailable."
            _persist_worker_failure(db, video_doc["_id"], msg)
            raise ServiceUnavailableError(
                message="Object detection model is unavailable.", detail=msg
            )
        try:
            db[VIDEOS_COLLECTION].update_one(
                {"_id": video_doc["_id"]},
                {
                    "$set": {
                        "status": VideoStatus.PROCESSING.value,
                        "error_message": None,
                        "updated_at": utc_now(),
                    }
                },
            )
            worker_res = vision_worker.process_video(
                video_path=video_path,
                frame_interval=frame_interval,
                confidence_threshold=confidence_thr,
                enable_tracking=options.enable_tracking,
                max_frames=options.max_frames,
                imgsz=settings.worker_yolo_imgsz,
            )
        except WorkerClientError as exc:
            _persist_worker_failure(db, video_doc["_id"], exc.message)
            raise ServiceUnavailableError(
                message="Object detection model is unavailable.", detail=exc.message
            ) from exc
        except PyMongoError as exc:
            raise ServiceUnavailableError(
                message="Database error while preparing video processing."
            ) from exc

        raw_caps = worker_res.get("capabilities") or {}
        capabilities = ModelCapabilities(
            class_names=tuple(str(n) for n in (raw_caps.get("class_names") or [])),
            supports_person=bool(raw_caps.get("supports_person", False)),
            supports_helmet=bool(raw_caps.get("supports_helmet", False)),
            supports_no_helmet=bool(raw_caps.get("supports_no_helmet", False)),
            supports_vest=bool(raw_caps.get("supports_vest", False)),
            supports_no_vest=bool(raw_caps.get("supports_no_vest", False)),
        )
        active_model_name = str(worker_res.get("model_name", model_file.name))
        frame_stream: list[tuple[int, float, Any, int, int, list[DetectedObject], Any | None]] = [
            (
                int(f["frame_index"]),
                float(f["timestamp_seconds"]),
                base_timestamp + timedelta(seconds=float(f["timestamp_seconds"])),
                int(f["width"]),
                int(f["height"]),
                _deserialize_worker_detections(list(f.get("detections") or [])),
                None,  # Lazy single-frame seek only when an incident is confirmed.
            )
            for f in (worker_res.get("frames") or [])
        ]
    else:
        # Injected detector path (used by isolated unit/API tests with FakePPEDetector).
        try:
            capabilities = detector.capabilities
        except (ModelNotConfiguredError, ModelLoadError) as exc:
            _persist_worker_failure(db, video_doc["_id"], str(exc))
            raise ServiceUnavailableError(
                message="Object detection model is unavailable.", detail=str(exc)
            ) from exc
        active_model_name = detector.model_name
        frame_stream = []

    warnings: list[str] = []
    if not capabilities.supports_person:
        warnings.append(
            "Model does not advertise a person/worker class; worker checks will yield no events."
        )
    if not capabilities.can_validate_helmet:
        warnings.append(
            "Model does not advertise helmet/no-helmet classes; helmet validation skipped."
        )
    if not capabilities.can_validate_vest:
        warnings.append(
            "Model does not advertise vest/no-vest classes; reflective vest validation skipped."
        )

    try:
        db[VIDEOS_COLLECTION].update_one(
            {"_id": video_doc["_id"]},
            {
                "$set": {
                    "status": VideoStatus.PROCESSING.value,
                    "error_message": None,
                    "updated_at": utc_now(),
                }
            },
        )
        # Strict camera scoping: only load enabled zones for THIS camera.
        zones = list(db[ZONES_COLLECTION].find({"camera_id": camera_id, "enabled": True}))
        rules = list(db[SAFETY_RULES_COLLECTION].find({"enabled": True}))
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while preparing video processing."
        ) from exc

    track_manager = TrackStateManager(max_missing_frames=settings.tracker_max_missing_frames)
    validator = TemporalIncidentValidator(
        temporal_window_frames=settings.ppe_temporal_window_frames,
        cooldown_seconds=settings.incident_dedup_cooldown_seconds,
    )

    sampled_frames = 0
    detections_recorded = 0
    incidents_created = 0
    evidence_saved = 0

    def _evaluate_and_store_frame(
        *,
        f_index: int,
        ts_sec: float,
        captured_at: Any,
        f_width: int,
        f_height: int,
        raw_detections: list[DetectedObject],
        frame_image: Any | None,
    ) -> None:
        nonlocal sampled_frames, detections_recorded, incidents_created, evidence_saved
        sampled_frames += 1
        tracked_detections = track_manager.update(f_index, raw_detections)

        if tracked_detections:
            db[DETECTIONS_COLLECTION].insert_one(
                {
                    "video_id": video_id,
                    "camera_id": camera_id,
                    "frame_index": f_index,
                    "timestamp_seconds": ts_sec,
                    "timestamp": captured_at,
                    "model_name": active_model_name,
                    "objects": [
                        {
                            "class_id": det.class_id,
                            "class_name": det.class_name,
                            "confidence": round(det.confidence, 4),
                            "track_id": det.track_id,
                            "bbox": det.bbox.to_dict(),
                        }
                        for det in tracked_detections
                    ],
                }
            )
            detections_recorded += len(tracked_detections)

        ppe_statuses = evaluate_worker_ppe(
            tracked_detections,
            capabilities,
            min_confidence=confidence_thr,
        )
        workers = [
            det
            for det in tracked_detections
            if _label_matches(det.class_name, PERSON_LABELS) and det.confidence >= confidence_thr
        ]
        zone_violations = evaluate_worker_zones(
            workers=workers,
            zones=zones,
            camera_id=camera_id,
            frame_width=f_width,
            frame_height=f_height,
        )
        candidates = evaluate_frame_rules(
            camera_id=camera_id,
            frame_index=f_index,
            timestamp_seconds=ts_sec,
            rules=rules,
            ppe_statuses=ppe_statuses,
            zone_violations=zone_violations,
        )
        confirmed = validator.validate_frame(candidates)

        for violation in confirmed:
            incident_id = f"inc_{uuid.uuid4().hex}"
            evidence_id: str | None = None
            ev_img = (
                frame_image
                if frame_image is not None
                else _read_single_video_frame(video_path, f_index)
            )

            if ev_img is not None:
                try:
                    saved = save_evidence_frame(
                        ev_img,
                        evidence_dir=settings.evidence_dir,
                        label=f"{violation.event_type.value} ({violation.confidence:.2f})",
                        bbox=violation.bbox,
                    )
                    evidence_id = f"ev_{uuid.uuid4().hex}"
                    db[EVIDENCE_COLLECTION].insert_one(
                        {
                            "evidence_id": evidence_id,
                            "incident_id": incident_id,
                            "video_id": video_id,
                            "camera_id": camera_id,
                            "file_name": saved.file_name,
                            "relative_path": saved.relative_path,
                            "media_type": saved.media_type.value,
                            "size_bytes": saved.size_bytes,
                            "sha256": saved.sha256,
                            "width": saved.width,
                            "height": saved.height,
                            "frame_index": f_index,
                            "timestamp_seconds": ts_sec,
                            "captured_at": captured_at,
                            "created_at": utc_now(),
                        }
                    )
                    evidence_saved += 1
                except Exception as ev_exc:
                    logger.error(
                        "Failed to capture evidence frame.",
                        extra={"incident_id": incident_id, "error_type": type(ev_exc).__name__},
                    )

            now = utc_now()
            db[INCIDENTS_COLLECTION].insert_one(
                {
                    "incident_id": incident_id,
                    "event_type": violation.event_type.value,
                    "status": IncidentStatus.OPEN.value,
                    "severity": violation.severity.value,
                    "camera_id": camera_id,
                    "video_id": video_id,
                    "zone_id": violation.zone_id,
                    "rule_id": violation.rule_id,
                    "rule_name": violation.rule_name,
                    "track_id": violation.track_id,
                    "confidence": round(violation.confidence, 4),
                    "frame_index": violation.frame_index,
                    "timestamp_seconds": violation.timestamp_seconds,
                    "timestamp": captured_at,
                    "bbox": violation.bbox.to_dict(),
                    "details": violation.details,
                    "evidence_id": evidence_id,
                    "dedup_key": violation.dedup_key,
                    "processing_metadata": {
                        "model_name": active_model_name,
                        "tracker": settings.yolo_tracker if options.enable_tracking else "disabled",
                        "confidence_threshold": confidence_thr,
                        "frame_interval": frame_interval,
                        "temporal_window_frames": settings.ppe_temporal_window_frames,
                        "execution_mode": "injected_detector"
                        if detector is not None
                        else "isolated_vision_worker",
                    },
                    "created_at": now,
                    "updated_at": now,
                }
            )
            incidents_created += 1

    try:
        if detector is None:
            for f_idx, ts_sec, cap_at, fw, fh, raw_dets, f_img in frame_stream:
                _evaluate_and_store_frame(
                    f_index=f_idx,
                    ts_sec=ts_sec,
                    captured_at=cap_at,
                    f_width=fw,
                    f_height=fh,
                    raw_detections=raw_dets,
                    frame_image=f_img,
                )
        else:
            for sample in iter_sampled_frames(
                video_path,
                frame_interval=frame_interval,
                max_frames=options.max_frames,
                base_timestamp=base_timestamp,
            ):
                raw_dets = detector.detect_and_track(
                    sample.image,
                    confidence=confidence_thr,
                    iou=settings.yolo_iou_threshold,
                    enable_tracking=options.enable_tracking,
                )
                _evaluate_and_store_frame(
                    f_index=sample.frame_index,
                    ts_sec=sample.timestamp_seconds,
                    captured_at=sample.captured_at,
                    f_width=sample.width,
                    f_height=sample.height,
                    raw_detections=raw_dets,
                    frame_image=sample.image,
                )
    except (VideoReadError, PyMongoError, RuntimeError) as exc:
        _persist_worker_failure(db, video_doc["_id"], str(exc))
        if isinstance(exc, PyMongoError):
            raise ServiceUnavailableError(
                message="Database error during video processing."
            ) from exc
        raise BadRequestError(message=f"Video processing failed: {exc}") from exc

    summary = ProcessingSummarySchema(
        model_name=active_model_name,
        tracker=settings.yolo_tracker if options.enable_tracking else "disabled",
        frame_interval=frame_interval,
        sampled_frames=sampled_frames,
        detections_recorded=detections_recorded,
        incidents_created=incidents_created,
        evidence_saved=evidence_saved,
        capabilities=capabilities.to_dict(),
        warnings=warnings,
    )
    now = utc_now()
    updates = {
        "status": VideoStatus.COMPLETED.value,
        "processing_summary": summary.model_dump(),
        "error_message": None,
        "updated_at": now,
        "processed_at": now,
    }
    try:
        db[VIDEOS_COLLECTION].update_one({"_id": video_doc["_id"]}, {"$set": updates})
        updated = db[VIDEOS_COLLECTION].find_one({"_id": video_doc["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error finalizing video status.") from exc

    logger.info(
        "Completed video processing.",
        extra={
            "video_id": video_id,
            "sampled_frames": sampled_frames,
            "detections_recorded": detections_recorded,
            "incidents_created": incidents_created,
            "evidence_saved": evidence_saved,
        },
    )
    return VideoProcessResponse(
        video=serialize_video(updated or {**video_doc, **updates}),
        processing_summary=summary,
    )
