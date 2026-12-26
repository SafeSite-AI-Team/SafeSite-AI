"""Reusable object detector interface and Ultralytics YOLO + ByteTrack implementation.

Design principles:
- Never fabricate detection results when no model is configured.
- Dynamically inspect ``model.names`` to advertise exact PPE capabilities.
- Keep detection/tracking behind ``ObjectDetector`` so custom PPE models drop in cleanly.
"""

from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
from typing import Any, Protocol

from app.core.config import Settings
from app.vision.schemas import BoundingBox, DetectedObject, ModelCapabilities

logger = logging.getLogger(__name__)

# Canonical lowercase label aliases recognized when inspecting a loaded model's class map.
PERSON_LABELS = frozenset({"person", "worker", "people", "human"})
HELMET_LABELS = frozenset({"helmet", "hardhat", "hard-hat", "hard_hat", "safety helmet"})
NO_HELMET_LABELS = frozenset(
    {"no-helmet", "no_helmet", "no helmet", "no-hardhat", "no_hardhat", "no hardhat", "no-hard-hat"}
)
VEST_LABELS = frozenset(
    {
        "vest",
        "safety vest",
        "safety-vest",
        "safety_vest",
        "reflective vest",
        "reflective jacket",
        "hi-vis",
        "high-vis",
    }
)
NO_VEST_LABELS = frozenset(
    {
        "no-vest",
        "no_vest",
        "no vest",
        "no-safety vest",
        "no_safety_vest",
        "no-safety-vest",
        "no reflective jacket",
    }
)


class ModelNotConfiguredError(RuntimeError):
    """Raised when YOLO_MODEL_PATH is not configured."""


class ModelLoadError(RuntimeError):
    """Raised when Ultralytics or the configured model weights cannot be loaded."""


def normalize_label(label: str) -> str:
    return " ".join(label.strip().lower().replace("_", " ").split())


def _label_matches(label: str, candidates: frozenset[str]) -> bool:
    norm = normalize_label(label)
    normalized_candidates = {normalize_label(item) for item in candidates}
    return norm in normalized_candidates


def infer_model_capabilities(class_names: list[str] | tuple[str, ...]) -> ModelCapabilities:
    """Derive explicit person/PPE capabilities from the model's advertised class names."""
    names = tuple(str(name) for name in class_names)
    return ModelCapabilities(
        class_names=names,
        supports_person=any(_label_matches(n, PERSON_LABELS) for n in names),
        supports_helmet=any(_label_matches(n, HELMET_LABELS) for n in names),
        supports_no_helmet=any(_label_matches(n, NO_HELMET_LABELS) for n in names),
        supports_vest=any(_label_matches(n, VEST_LABELS) for n in names),
        supports_no_vest=any(_label_matches(n, NO_VEST_LABELS) for n in names),
    )


class ObjectDetector(Protocol):
    """Protocol implemented by real YOLO detectors and unit-test fakes."""

    @property
    def model_name(self) -> str: ...

    @property
    def capabilities(self) -> ModelCapabilities: ...

    def detect_and_track(
        self,
        frame: Any,
        *,
        confidence: float | None = None,
        iou: float | None = None,
        enable_tracking: bool = True,
    ) -> list[DetectedObject]: ...


class UltralyticsYOLODetector:
    """Lazy-loading Ultralytics YOLO detector with optional ByteTrack tracking."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model: Any = None
        self._capabilities: ModelCapabilities | None = None
        self._model_path = (
            Path(settings.yolo_model_path.strip()) if settings.yolo_model_configured else None
        )

    @property
    def model_name(self) -> str:
        return self._model_path.name if self._model_path is not None else "unconfigured"

    @property
    def capabilities(self) -> ModelCapabilities:
        self._ensure_loaded()
        assert self._capabilities is not None
        return self._capabilities

    def _ensure_loaded(self) -> Any:
        if self._model is not None:
            return self._model

        if self._model_path is None:
            raise ModelNotConfiguredError(
                "YOLO_MODEL_PATH is not configured. "
                "Set it in backend/.env to a valid .pt weights file."
            )
        if not self._model_path.is_file():
            raise ModelLoadError(f"Configured YOLO model file not found: {self._model_path.name}")

        try:
            from ultralytics import YOLO  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ModelLoadError(
                "The 'ultralytics' package is not installed. Install it to run real YOLO inference."
            ) from exc

        try:
            model = YOLO(str(self._model_path))
        except Exception as exc:
            raise ModelLoadError(f"Failed to load YOLO weights: {type(exc).__name__}") from exc

        raw_names = getattr(model, "names", {})
        if isinstance(raw_names, dict):
            names = [str(v) for _, v in sorted(raw_names.items(), key=lambda kv: kv[0])]
        else:
            names = [str(v) for v in raw_names]

        self._model = model
        self._capabilities = infer_model_capabilities(names)
        logger.info(
            "Loaded YOLO model.",
            extra={
                "model": self._model_path.name,
                "class_count": len(names),
                "can_validate_helmet": self._capabilities.can_validate_helmet,
                "can_validate_vest": self._capabilities.can_validate_vest,
            },
        )
        return self._model

    def detect_and_track(
        self,
        frame: Any,
        *,
        confidence: float | None = None,
        iou: float | None = None,
        enable_tracking: bool = True,
    ) -> list[DetectedObject]:
        """Run YOLO detection (and ByteTrack tracking when enabled) on a single BGR frame."""
        model = self._ensure_loaded()
        conf = confidence if confidence is not None else self._settings.yolo_confidence_threshold
        iou_thr = iou if iou is not None else self._settings.yolo_iou_threshold

        if enable_tracking:
            results = model.track(
                source=frame,
                conf=conf,
                iou=iou_thr,
                persist=True,
                tracker=self._settings.yolo_tracker,
                verbose=False,
            )
        else:
            results = model.predict(
                source=frame,
                conf=conf,
                iou=iou_thr,
                verbose=False,
            )

        detections: list[DetectedObject] = []
        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None or len(boxes) == 0:
                continue

            names = getattr(result, "names", getattr(model, "names", {}))
            xyxy_list = boxes.xyxy.cpu().tolist()
            conf_list = boxes.conf.cpu().tolist()
            cls_list = boxes.cls.cpu().tolist()
            raw_ids = getattr(boxes, "id", None)
            id_list = raw_ids.cpu().tolist() if raw_ids is not None else [None] * len(xyxy_list)

            for xyxy, score, cls_idx, track_id in zip(
                xyxy_list, conf_list, cls_list, id_list, strict=False
            ):
                class_id = int(cls_idx)
                class_name = (
                    str(names.get(class_id, class_id)) if isinstance(names, dict) else str(class_id)
                )
                detections.append(
                    DetectedObject(
                        class_id=class_id,
                        class_name=class_name,
                        confidence=float(score),
                        bbox=BoundingBox(
                            x1=float(xyxy[0]),
                            y1=float(xyxy[1]),
                            x2=float(xyxy[2]),
                            y2=float(xyxy[3]),
                        ),
                        track_id=int(track_id) if track_id is not None else None,
                    )
                )

        return detections


def inspect_model_status(
    settings: Settings,
    *,
    worker_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return truthful config/worker/model status without importing Torch or loading weights."""
    configured = settings.yolo_model_configured
    model_path = Path(settings.yolo_model_path.strip()) if configured else None
    weights_exist = bool(model_path and model_path.is_file())
    ultralytics_installed = importlib.util.find_spec("ultralytics") is not None

    w = worker_status or {}
    worker_running = bool(w.get("worker_running", False))
    model_loaded = bool(worker_running and w.get("model_loaded", False))
    caps = w.get("capabilities") if isinstance(w.get("capabilities"), dict) else None
    class_names = (
        list(w["class_names"])
        if isinstance(w.get("class_names"), list)
        else (
            list(caps["class_names"])
            if caps and isinstance(caps.get("class_names"), list)
            else None
        )
    )
    last_error = w.get("last_error")

    if not configured:
        status = "unconfigured"
        message = "YOLO_MODEL_PATH is not set in backend/.env."
    elif not weights_exist:
        status = "weights_missing"
        message = f"Configured weights file does not exist: {model_path.name if model_path else ''}"
    elif not ultralytics_installed:
        status = "dependency_missing"
        message = "The 'ultralytics' package is not installed in the backend environment."
    elif model_loaded:
        status = "ready"
        message = "Isolated vision worker is running with model weights loaded."
    elif worker_running:
        status = "worker_idle"
        message = "Isolated vision worker is running; model loads lazily on first inference."
    else:
        status = "configured"
        message = (
            "Model weights and Ultralytics are available; isolated vision worker is stopped "
            "and spawns lazily on first processing request."
        )

    return {
        "status": status,
        "configured": configured,
        "model_file": model_path.name if model_path is not None else None,
        "weights_exist": weights_exist,
        "ultralytics_installed": ultralytics_installed,
        "tracker": settings.yolo_tracker,
        "confidence_threshold": settings.yolo_confidence_threshold,
        "iou_threshold": settings.yolo_iou_threshold,
        "message": message,
        "worker_running": worker_running,
        "model_loaded": model_loaded,
        "inference_available": bool(configured and weights_exist and ultralytics_installed),
        "model_architecture": w.get("model_architecture"),
        "device": w.get("device"),
        "class_names": class_names,
        "supports_person": caps.get("supports_person") if caps else None,
        "supports_helmet": caps.get("supports_helmet") if caps else None,
        "supports_no_helmet": caps.get("supports_no_helmet") if caps else None,
        "supports_vest": caps.get("supports_vest") if caps else None,
        "supports_no_vest": caps.get("supports_no_vest") if caps else None,
        "can_validate_helmet": caps.get("can_validate_helmet") if caps else None,
        "can_validate_vest": caps.get("can_validate_vest") if caps else None,
        "last_error": last_error,
    }
