"""Stdlib-only client adapter for the remote Modal YOLO PPE inference service.

Scope:
- Single-image detection (``POST /detect``) and TTL-cached readiness checks
  (``GET /health``) ONLY. Does NOT claim or implement full video processing.
- Leaves existing local ``UltralyticsYOLODetector`` and ``vision_worker.py``
  completely unchanged.
- Zero external HTTP dependencies (uses Python stdlib ``urllib.request``).
- Disables HTTP redirects so ``X-API-Key`` is never forwarded to another host.
- Never logs API keys, headers, raw image bytes, or raw upstream response bodies.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import Settings
from app.core.exceptions import BadRequestError, ServiceUnavailableError
from app.schemas.video import ImageDetectionItem, ImageDetectResponse

logger = logging.getLogger(__name__)

USER_AGENT = "safesite-ai-backend/1.0"
MAX_UPSTREAM_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MiB ceiling on upstream JSON payloads
FAILURE_CACHE_MAX_TTL_SECONDS = 15.0

ALLOWED_IMAGE_MIMES = frozenset(
    {
        "image/jpeg",
        "image/jpg",
        "image/png",
        "image/webp",
        "image/bmp",
        "application/octet-stream",
    }
)

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_CACHE_LOCK = threading.Lock()
_HEALTH_CACHE: dict[tuple[str, bool], tuple[float, dict[str, Any]]] = {}


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block redirects so X-API-Key cannot leak to a redirected host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


_NO_REDIRECT_OPENER = urllib.request.build_opener(_NoRedirectHandler())


class _RemoteHealthPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: str = "unavailable"
    model_loaded: bool = False
    model_file: str | None = None
    model_architecture: str | None = None
    sha256_verified: bool | None = None
    device: str | None = None
    class_count: int | None = Field(default=None, ge=0)
    class_names: list[str] | None = None
    capabilities: dict[str, Any] | None = None
    load_time_ms: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    error: str | None = None


class _RemoteDetectPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    model_name: str = Field(..., min_length=1, max_length=128)
    model_architecture: str | None = None
    device: str | None = None
    imgsz: int = Field(..., ge=1, le=4096)
    confidence_threshold: float = Field(..., ge=0.0, le=1.0, allow_inf_nan=False)
    iou_threshold: float = Field(..., ge=0.0, le=1.0, allow_inf_nan=False)
    image_width: int = Field(..., ge=1, le=32768)
    image_height: int = Field(..., ge=1, le=32768)
    detections: list[ImageDetectionItem] = Field(default_factory=list)
    capabilities: dict[str, Any] = Field(default_factory=dict)
    latency_ms: float = Field(..., ge=0.0, allow_inf_nan=False)
    model_load_ms: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)


def clear_remote_health_cache() -> None:
    """Clear the cached remote Modal health check state (used by tests)."""
    with _CACHE_LOCK:
        _HEALTH_CACHE.clear()


def _detect_image_format(data: bytes) -> tuple[str, str] | None:
    """Verify supported image magic bytes and return ``(canonical_mime, extension)``."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    if data.startswith(b"BM"):
        return "image/bmp", ".bmp"
    return None


def _sanitize_upload_filename(raw_name: str | None, fallback_ext: str) -> str:
    base = (raw_name or "").replace("\\", "/").split("/")[-1].strip().replace("\x00", "")
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    if not cleaned:
        return f"image{fallback_ext}"
    return cleaned[:120]


def validate_image_payload(
    *,
    data: bytes,
    content_type: str | None,
    filename: str | None,
    max_bytes: int,
) -> tuple[str, str]:
    """Validate uploaded image size, MIME type, and magic bytes.

    Returns ``(safe_filename, canonical_mime)``.
    """
    if not data:
        raise BadRequestError(message="Uploaded image file is empty.")
    if len(data) > max_bytes:
        max_mb = max(1, max_bytes // (1024 * 1024))
        raise BadRequestError(message=f"Image exceeds maximum allowed size of {max_mb} MB.")

    mime = (content_type or "").split(";")[0].strip().lower()
    if mime and mime not in ALLOWED_IMAGE_MIMES:
        raise BadRequestError(
            message=f"Unsupported image content type '{mime}'.",
            detail={"allowed_content_types": sorted(ALLOWED_IMAGE_MIMES)},
        )

    detected = _detect_image_format(data)
    if detected is None:
        raise BadRequestError(
            message=(
                "Uploaded file content does not match a supported image format "
                "(JPEG, PNG, WEBP, BMP)."
            )
        )
    canonical_mime, ext = detected
    return _sanitize_upload_filename(filename, ext), canonical_mime


def _build_multipart_body(
    *,
    field_name: str,
    filename: str,
    mime_type: str,
    file_bytes: bytes,
) -> tuple[bytes, str]:
    boundary = f"----SafeSiteModal{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
        f"Content-Type: {mime_type}\r\n\r\n"
    ).encode("ascii")
    body += file_bytes
    body += f"\r\n--{boundary}--\r\n".encode("ascii")
    return body, f"multipart/form-data; boundary={boundary}"


def _reject_non_finite_json(token: str) -> Any:
    raise ValueError(f"Non-finite JSON constant not allowed: {token}")


def _read_bounded_json(response: Any) -> dict[str, Any]:
    raw = response.read(MAX_UPSTREAM_RESPONSE_BYTES + 1)
    if len(raw) > MAX_UPSTREAM_RESPONSE_BYTES:
        raise ValueError("Upstream response exceeded size limit.")
    parsed = json.loads(raw.decode("utf-8"), parse_constant=_reject_non_finite_json)
    if not isinstance(parsed, dict):
        raise ValueError("Upstream JSON payload must be an object.")
    return parsed


def _open_request(
    req: urllib.request.Request,
    *,
    timeout_seconds: float,
    opener: Any | None = None,
) -> Any:
    if opener is not None:
        return opener(req, timeout=timeout_seconds)
    return _NO_REDIRECT_OPENER.open(req, timeout=timeout_seconds)


def _base_remote_status(
    settings: Settings,
    *,
    status: str,
    message: str,
    configured: bool,
    model_loaded: bool = False,
    last_error: str | None = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "configured": configured,
        "model_file": "best.pt" if configured else None,
        "weights_exist": model_loaded,
        "ultralytics_installed": False,
        "tracker": "none",
        "confidence_threshold": settings.yolo_confidence_threshold,
        "iou_threshold": settings.yolo_iou_threshold,
        "message": message,
        "worker_running": False,
        "model_loaded": model_loaded,
        "inference_available": model_loaded,
        "model_architecture": None,
        "device": None,
        "class_names": None,
        "supports_person": None,
        "supports_helmet": None,
        "supports_no_helmet": None,
        "supports_vest": None,
        "supports_no_vest": None,
        "can_validate_helmet": None,
        "can_validate_vest": None,
        "last_error": last_error,
        "inference_backend": "remote_modal",
        "video_processing_supported": False,
    }


def _sanitized_remote_error(raw: str | None) -> str | None:
    if not raw:
        return None
    return " ".join(str(raw).splitlines()).strip()[:200] or None


def inspect_remote_model_status(
    settings: Settings,
    *,
    opener: Any | None = None,
) -> dict[str, Any]:
    """Return TTL-cached readiness of the remote Modal YOLO service (no secrets exposed)."""
    base_url = settings.modal_yolo_base_url.strip().rstrip("/")
    has_key = bool(settings.modal_yolo_api_key.get_secret_value().strip())
    if not base_url or not has_key:
        return _base_remote_status(
            settings,
            status="unconfigured",
            message=(
                "Remote Modal YOLO service is enabled, but MODAL_YOLO_BASE_URL or "
                "MODAL_YOLO_API_KEY is missing."
            ),
            configured=False,
        )

    cache_key = (base_url, has_key)
    ttl = float(settings.modal_yolo_health_ttl_seconds)
    now = time.monotonic()
    if ttl > 0.0:
        with _CACHE_LOCK:
            cached = _HEALTH_CACHE.get(cache_key)
            if cached is not None and now < cached[0]:
                return dict(cached[1])

    health_url = f"{base_url}/health"
    req = urllib.request.Request(
        health_url,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        method="GET",
    )

    result: dict[str, Any]
    is_healthy = False
    try:
        with _open_request(
            req, timeout_seconds=settings.modal_yolo_health_timeout_seconds, opener=opener
        ) as resp:
            status_code = int(getattr(resp, "status", 0) or resp.getcode() or 0)
            if status_code != 200:
                raise urllib.error.HTTPError(
                    health_url, status_code, "Unexpected status", None, None
                )
            payload = _RemoteHealthPayload.model_validate(_read_bounded_json(resp))
    except urllib.error.HTTPError as exc:
        code = int(getattr(exc, "code", 0) or 0)
        msg = (
            "Remote Modal health check redirected unexpectedly."
            if 300 <= code < 400
            else f"Remote Modal health check returned HTTP {code}."
        )
        logger.warning("Remote Modal health check HTTP error.", extra={"status_code": code})
        result = _base_remote_status(
            settings,
            status="unavailable",
            message=msg,
            configured=True,
            last_error=msg,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        msg = "Remote Modal inference service is unreachable or timed out."
        logger.warning(
            "Remote Modal health check network error.",
            extra={"error_type": type(exc).__name__},
        )
        result = _base_remote_status(
            settings,
            status="unavailable",
            message=msg,
            configured=True,
            last_error=msg,
        )
    except (ValidationError, ValueError, UnicodeDecodeError) as exc:
        msg = "Remote Modal health check returned an invalid response."
        logger.warning(
            "Remote Modal health check validation error.",
            extra={"error_type": type(exc).__name__},
        )
        result = _base_remote_status(
            settings,
            status="unavailable",
            message=msg,
            configured=True,
            last_error=msg,
        )
    else:
        caps = payload.capabilities or {}
        class_names = (
            list(payload.class_names)
            if isinstance(payload.class_names, list)
            else (
                list(caps["class_names"])
                if isinstance(caps.get("class_names"), list)
                else None
            )
        )
        model_loaded = bool(payload.model_loaded and payload.status == "ready")
        is_healthy = model_loaded
        result = _base_remote_status(
            settings,
            status="ready" if model_loaded else "unavailable",
            message=(
                "Remote Modal YOLO service is ready for single-image PPE detection "
                "(full video processing is not supported by this integration)."
                if model_loaded
                else (
                    _sanitized_remote_error(payload.error)
                    or "Remote Modal YOLO model is not loaded."
                )
            ),
            configured=True,
            model_loaded=model_loaded,
            last_error=None if model_loaded else _sanitized_remote_error(payload.error),
        )
        result.update(
            {
                "model_file": payload.model_file or "best.pt",
                "model_architecture": payload.model_architecture,
                "device": payload.device,
                "class_names": class_names,
                "supports_person": caps.get("supports_person"),
                "supports_helmet": caps.get("supports_helmet"),
                "supports_no_helmet": caps.get("supports_no_helmet"),
                "supports_vest": caps.get("supports_vest"),
                "supports_no_vest": caps.get("supports_no_vest"),
                "can_validate_helmet": caps.get("can_validate_helmet"),
                "can_validate_vest": caps.get("can_validate_vest"),
            }
        )

    if ttl > 0.0:
        effective_ttl = ttl if is_healthy else min(ttl, FAILURE_CACHE_MAX_TTL_SECONDS)
        with _CACHE_LOCK:
            _HEALTH_CACHE[cache_key] = (time.monotonic() + effective_ttl, dict(result))

    return result


def detect_image_with_modal(
    *,
    image_bytes: bytes,
    filename: str | None,
    content_type: str | None,
    settings: Settings,
    confidence: float | None = None,
    iou: float | None = None,
    imgsz: int | None = None,
    opener: Any | None = None,
) -> ImageDetectResponse:
    """Send a single validated image to Modal ``POST /detect`` and validate its JSON response."""
    if not settings.modal_yolo_configured:
        raise ServiceUnavailableError(
            message="Remote single-image YOLO inference is not enabled or configured."
        )

    safe_name, canonical_mime = validate_image_payload(
        data=image_bytes,
        content_type=content_type,
        filename=filename,
        max_bytes=settings.modal_yolo_max_image_bytes,
    )

    conf = confidence if confidence is not None else settings.yolo_confidence_threshold
    iou_thr = iou if iou is not None else settings.yolo_iou_threshold
    img_size = imgsz if imgsz is not None else settings.worker_yolo_imgsz

    query = urllib.parse.urlencode(
        {"confidence": conf, "iou": iou_thr, "imgsz": img_size}
    )
    base_url = settings.modal_yolo_base_url.strip().rstrip("/")
    detect_url = f"{base_url}/detect?{query}"

    body, multipart_content_type = _build_multipart_body(
        field_name="file",
        filename=safe_name,
        mime_type=canonical_mime,
        file_bytes=image_bytes,
    )
    api_key = settings.modal_yolo_api_key.get_secret_value().strip()
    req = urllib.request.Request(
        detect_url,
        data=body,
        headers={
            "X-API-Key": api_key,
            "Accept": "application/json",
            "Content-Type": multipart_content_type,
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )

    try:
        with _open_request(
            req, timeout_seconds=settings.modal_yolo_timeout_seconds, opener=opener
        ) as resp:
            status_code = int(getattr(resp, "status", 0) or resp.getcode() or 0)
            if status_code != 200:
                raise urllib.error.HTTPError(
                    detect_url, status_code, "Unexpected status", None, None
                )
            parsed = _RemoteDetectPayload.model_validate(_read_bounded_json(resp))
    except urllib.error.HTTPError as exc:
        code = int(getattr(exc, "code", 0) or 0)
        logger.warning("Remote Modal detect HTTP error.", extra={"status_code": code})
        if code in (401, 403):
            raise ServiceUnavailableError(
                message="Remote inference authentication failed."
            ) from exc
        if code in (400, 413):
            raise BadRequestError(
                message="Remote inference service rejected the uploaded image."
            ) from exc
        if 300 <= code < 400:
            raise ServiceUnavailableError(
                message="Remote inference service redirected unexpectedly."
            ) from exc
        raise ServiceUnavailableError(
            message="Remote inference service is unavailable."
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning(
            "Remote Modal detect network error.",
            extra={"error_type": type(exc).__name__},
        )
        raise ServiceUnavailableError(
            message="Remote inference service timed out or is unreachable."
        ) from exc
    except (ValidationError, ValueError, UnicodeDecodeError) as exc:
        logger.warning(
            "Remote Modal detect response validation failed.",
            extra={"error_type": type(exc).__name__},
        )
        raise ServiceUnavailableError(
            message="Remote inference service returned an invalid response."
        ) from exc

    return ImageDetectResponse(
        execution_mode="remote_modal",
        model_name=parsed.model_name,
        model_architecture=parsed.model_architecture,
        device=parsed.device,
        imgsz=parsed.imgsz,
        confidence_threshold=parsed.confidence_threshold,
        iou_threshold=parsed.iou_threshold,
        image_width=parsed.image_width,
        image_height=parsed.image_height,
        detections=parsed.detections,
        capabilities=parsed.capabilities,
        latency_ms=parsed.latency_ms,
        model_load_ms=parsed.model_load_ms,
    )
