"""Isolated YOLO26n + ByteTrack vision worker process (JSON Lines over stdin/stdout).

Run strictly as a separate OS subprocess:
    python -m app.workers.vision_worker --model-path <path> --approved-dir <dir> ...

Hard isolation rules:
- May import: ``torch``, ``torchvision``, ``ultralytics``, ``cv2``, ``lap``, ``numpy``.
- Must NEVER import: ``faiss``, ``sentence_transformers``, ``pymongo``, or ``fastapi``.
- All logs and library stdout chatter are redirected to ``stderr`` so ``stdout``
  contains strictly versioned JSON-Lines protocol responses.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.vision.detector import (
    ModelLoadError,
    ModelNotConfiguredError,
    UltralyticsYOLODetector,
)
from app.vision.video_reader import VideoReadError, configure_ffmpeg_logging, iter_sampled_frames
from app.workers.protocol import (
    ERR_INFERENCE_ERROR,
    ERR_INVALID_REQUEST,
    ERR_MESSAGE_TOO_LARGE,
    ERR_MODEL_LOAD_ERROR,
    ERR_MODEL_NOT_CONFIGURED,
    ERR_PATH_REJECTED,
    ERR_UNSUPPORTED_OP,
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
    build_error_response,
    build_ok_response,
    sanitize_error_text,
    validate_contained_path,
)

# Keep stdout strictly reserved for IPC frames; send all diagnostics to stderr.
_PROTOCOL_OUT = sys.stdout
logger = logging.getLogger("safesite.vision_worker")


def _configure_stderr_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s | %(levelname)s | vision_worker | %(message)s",
    )


def _send(payload: dict[str, Any]) -> None:
    line = json.dumps(payload, separators=(",", ":"))
    _PROTOCOL_OUT.write(line + "\n")
    _PROTOCOL_OUT.flush()


class VisionWorkerRuntime:
    """Holds lazy Ultralytics YOLO state inside the isolated vision worker process."""

    def __init__(
        self,
        *,
        model_path: str,
        confidence_threshold: float,
        iou_threshold: float,
        tracker: str,
        default_imgsz: int,
        approved_dirs: list[Path],
    ) -> None:
        self._model_path = model_path.strip()
        self._confidence = confidence_threshold
        self._iou = iou_threshold
        self._tracker = tracker
        self._default_imgsz = default_imgsz
        self._approved_dirs = approved_dirs
        self._detector: UltralyticsYOLODetector | None = None
        self._model_loaded = False
        self._architecture: str | None = None
        self._device: str = "cpu"
        self._load_time_ms: float | None = None
        self._last_error: str | None = None

    @property
    def _configured(self) -> bool:
        return bool(self._model_path)

    @property
    def _weights_exist(self) -> bool:
        return bool(self._model_path and Path(self._model_path).is_file())

    def _build_detector_settings(self) -> Any:
        return SimpleNamespace(
            yolo_model_path=self._model_path,
            yolo_model_configured=self._configured,
            yolo_confidence_threshold=self._confidence,
            yolo_iou_threshold=self._iou,
            yolo_tracker=self._tracker,
        )

    def _ensure_loaded(self) -> UltralyticsYOLODetector:
        if self._detector is not None and self._model_loaded:
            return self._detector

        started = time.perf_counter()
        try:
            with contextlib.redirect_stdout(sys.stderr):
                import torch  # noqa: PLC0415

                self._device = "cuda" if torch.cuda.is_available() else "cpu"
                detector = UltralyticsYOLODetector(self._build_detector_settings())
                _ = detector.capabilities  # triggers lazy YOLO() load
                raw_model = getattr(detector, "_model", None)
                inner = getattr(raw_model, "model", None)
                head_name = None
                if inner is not None and hasattr(inner, "model"):
                    try:
                        head_name = type(inner.model[-1]).__name__
                    except Exception:
                        head_name = None
                model_cls = type(raw_model).__name__ if raw_model is not None else "YOLO"
                self._architecture = f"{model_cls}/{head_name}" if head_name else model_cls
                self._detector = detector
                self._model_loaded = True
                self._load_time_ms = round((time.perf_counter() - started) * 1000.0, 2)
                self._last_error = None
                logger.info(
                    "Loaded YOLO model file=%s arch=%s device=%s load_ms=%.2f",
                    detector.model_name,
                    self._architecture,
                    self._device,
                    self._load_time_ms,
                )
                return detector
        except (ModelNotConfiguredError, ModelLoadError) as exc:
            self._last_error = sanitize_error_text(str(exc))
            raise
        except Exception as exc:
            self._last_error = sanitize_error_text(
                f"Unexpected model load failure: {type(exc).__name__}"
            )
            raise ModelLoadError(self._last_error) from exc

    def handle_health(self) -> dict[str, Any]:
        caps_dict = None
        class_names = None
        if self._model_loaded and self._detector is not None:
            caps = self._detector.capabilities
            caps_dict = caps.to_dict()
            class_names = list(caps.class_names)

        return {
            "status": "ready"
            if self._model_loaded
            else ("configured" if self._weights_exist else "unconfigured"),
            "protocol_version": PROTOCOL_VERSION,
            "worker": "vision",
            "pid": os.getpid(),
            "model_configured": self._configured,
            "weights_exist": self._weights_exist,
            "model_loaded": self._model_loaded,
            "model_file": Path(self._model_path).name if self._configured else None,
            "model_architecture": self._architecture,
            "device": self._device if self._model_loaded else None,
            "class_names": class_names,
            "capabilities": caps_dict,
            "load_time_ms": self._load_time_ms,
            "last_error": self._last_error,
            "forbidden_modules_loaded": [
                m
                for m in ("faiss", "sentence_transformers", "pymongo", "fastapi")
                if m in sys.modules
            ],
        }

    def handle_detect_image(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(payload.get("image_path", ""))
        image_path = validate_contained_path(raw_path, self._approved_dirs)
        conf = float(payload.get("confidence_threshold", self._confidence))
        iou = float(payload.get("iou_threshold", self._iou))
        imgsz = int(payload.get("imgsz", self._default_imgsz))

        detector = self._ensure_loaded()
        configure_ffmpeg_logging()
        import cv2  # noqa: PLC0415

        frame = cv2.imread(str(image_path))
        if frame is None:
            raise ValueError(f"Image could not be decoded: {image_path.name}")

        height, width = frame.shape[:2]
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(sys.stderr):
            raw_model = detector._ensure_loaded()  # noqa: SLF001
            results = raw_model.predict(
                source=frame,
                imgsz=imgsz,
                conf=conf,
                iou=iou,
                device=self._device,
                verbose=False,
            )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        detections: list[dict[str, Any]] = []
        for res in results:
            boxes = getattr(res, "boxes", None)
            if boxes is None or len(boxes) == 0:
                continue
            names = getattr(res, "names", getattr(raw_model, "names", {}))
            for xyxy, score, cls_idx in zip(
                boxes.xyxy.cpu().tolist(),
                boxes.conf.cpu().tolist(),
                boxes.cls.cpu().tolist(),
                strict=False,
            ):
                cid = int(cls_idx)
                cname = str(names.get(cid, cid)) if isinstance(names, dict) else str(cid)
                detections.append(
                    {
                        "class_id": cid,
                        "class_name": cname,
                        "confidence": round(float(score), 4),
                        "bbox": {
                            "x1": round(float(xyxy[0]), 2),
                            "y1": round(float(xyxy[1]), 2),
                            "x2": round(float(xyxy[2]), 2),
                            "y2": round(float(xyxy[3]), 2),
                        },
                        "track_id": None,
                    }
                )

        return {
            "model_name": detector.model_name,
            "model_architecture": self._architecture,
            "device": self._device,
            "imgsz": imgsz,
            "image_width": int(width),
            "image_height": int(height),
            "detections": detections,
            "capabilities": detector.capabilities.to_dict(),
            "latency_ms": latency_ms,
            "model_load_ms": self._load_time_ms,
        }

    def handle_process_video(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(payload.get("video_path", ""))
        video_path = validate_contained_path(raw_path, self._approved_dirs)
        frame_interval = max(1, int(payload.get("frame_interval", 5)))
        conf = float(payload.get("confidence_threshold", self._confidence))
        iou = float(payload.get("iou_threshold", self._iou))
        enable_tracking = bool(payload.get("enable_tracking", True))
        max_frames_raw = payload.get("max_frames")
        max_frames = int(max_frames_raw) if max_frames_raw is not None else None
        imgsz = int(payload.get("imgsz", self._default_imgsz))

        detector = self._ensure_loaded()
        frames_out: list[dict[str, Any]] = []
        total_dets = 0
        infer_ms_total = 0.0
        total_t0 = time.perf_counter()

        with contextlib.redirect_stdout(sys.stderr):
            for sample in iter_sampled_frames(
                video_path,
                frame_interval=frame_interval,
                max_frames=max_frames,
            ):
                t_inf = time.perf_counter()
                dets = detector.detect_and_track(
                    sample.image,
                    confidence=conf,
                    iou=iou,
                    enable_tracking=enable_tracking,
                )
                infer_ms_total += (time.perf_counter() - t_inf) * 1000.0
                serialized_dets = [
                    {
                        "class_id": d.class_id,
                        "class_name": d.class_name,
                        "confidence": round(float(d.confidence), 4),
                        "bbox": d.bbox.to_dict(),
                        "track_id": d.track_id,
                    }
                    for d in dets
                ]
                total_dets += len(serialized_dets)
                frames_out.append(
                    {
                        "frame_index": sample.frame_index,
                        "timestamp_seconds": sample.timestamp_seconds,
                        "width": sample.width,
                        "height": sample.height,
                        "detections": serialized_dets,
                    }
                )

        total_ms = round((time.perf_counter() - total_t0) * 1000.0, 2)
        return {
            "model_name": detector.model_name,
            "model_architecture": self._architecture,
            "device": self._device,
            "tracker": self._tracker if enable_tracking else "disabled",
            "imgsz": imgsz,
            "capabilities": detector.capabilities.to_dict(),
            "sampled_frames": len(frames_out),
            "detections_recorded": total_dets,
            "frames": frames_out,
            "stats": {
                "inference_ms": round(infer_ms_total, 2),
                "total_ms": total_ms,
                "model_load_ms": self._load_time_ms,
            },
        }

    def shutdown(self) -> dict[str, Any]:
        self._detector = None
        self._model_loaded = False
        logger.info("Vision worker shutting down cleanly.")
        return {"status": "shutdown", "pid": os.getpid()}


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SafeSite AI isolated YOLO vision worker")
    parser.add_argument("--model-path", default="", help="Path to YOLO .pt weights file")
    parser.add_argument("--confidence", type=float, default=0.35)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--tracker", default="bytetrack.yaml")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument(
        "--approved-dir",
        action="append",
        default=[],
        help="Approved directory for video/image inputs (repeatable)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _configure_stderr_logging()
    configure_ffmpeg_logging()
    args = _parse_args(argv)
    approved_dirs = [Path(p).resolve() for p in args.approved_dir]
    runtime = VisionWorkerRuntime(
        model_path=args.model_path,
        confidence_threshold=args.confidence,
        iou_threshold=args.iou,
        tracker=args.tracker,
        default_imgsz=args.imgsz,
        approved_dirs=approved_dirs,
    )
    logger.info("Vision worker started pid=%s approved_dirs=%d", os.getpid(), len(approved_dirs))

    for raw_line in sys.stdin:
        if len(raw_line.encode("utf-8")) > MAX_MESSAGE_BYTES:
            _send(build_error_response("", ERR_MESSAGE_TOO_LARGE, "Request exceeds size limit."))
            continue
        stripped = raw_line.strip()
        if not stripped:
            continue

        req_id = ""
        try:
            msg = json.loads(stripped)
            if not isinstance(msg, dict):
                raise ValueError("Request must be a JSON object.")
            req_id = str(msg.get("request_id", ""))
            if msg.get("protocol_version") != PROTOCOL_VERSION:
                _send(
                    build_error_response(
                        req_id,
                        ERR_INVALID_REQUEST,
                        f"Unsupported protocol version: {msg.get('protocol_version')!r}",
                    )
                )
                continue
            op = str(msg.get("op", ""))
            payload = msg.get("payload") or {}
            if not isinstance(payload, dict):
                raise ValueError("Request payload must be a JSON object.")
        except Exception as exc:
            _send(build_error_response(req_id, ERR_INVALID_REQUEST, sanitize_error_text(str(exc))))
            continue

        try:
            if op == "health":
                _send(build_ok_response(req_id, runtime.handle_health()))
            elif op == "detect_image":
                _send(build_ok_response(req_id, runtime.handle_detect_image(payload)))
            elif op == "process_video":
                _send(build_ok_response(req_id, runtime.handle_process_video(payload)))
            elif op == "shutdown":
                _send(build_ok_response(req_id, runtime.shutdown()))
                return 0
            else:
                _send(build_error_response(req_id, ERR_UNSUPPORTED_OP, f"Unsupported op: {op}"))
        except ModelNotConfiguredError as exc:
            _send(
                build_error_response(
                    req_id, ERR_MODEL_NOT_CONFIGURED, sanitize_error_text(str(exc))
                )
            )
        except ModelLoadError as exc:
            _send(build_error_response(req_id, ERR_MODEL_LOAD_ERROR, sanitize_error_text(str(exc))))
        except ValueError as exc:
            _send(build_error_response(req_id, ERR_PATH_REJECTED, sanitize_error_text(str(exc))))
        except VideoReadError as exc:
            _send(build_error_response(req_id, ERR_INFERENCE_ERROR, sanitize_error_text(str(exc))))
        except Exception as exc:
            logger.exception("Vision worker operation failed op=%s", op)
            _send(
                build_error_response(
                    req_id,
                    ERR_INFERENCE_ERROR,
                    sanitize_error_text(f"{type(exc).__name__}: {exc}"),
                )
            )

    runtime.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
