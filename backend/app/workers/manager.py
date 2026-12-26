"""Singleton lifecycle manager for the isolated vision and embedding workers."""

from __future__ import annotations

import logging
import sys
import threading
from typing import Any

from app.core.config import BACKEND_ROOT, Settings, get_settings
from app.workers.clients import EmbeddingWorkerClient, VisionWorkerClient

logger = logging.getLogger(__name__)

_FORBIDDEN_API_MODULES = ("torch", "torchvision", "ultralytics", "sentence_transformers")


class WorkerManager:
    """Owns at most one VisionWorkerClient and one EmbeddingWorkerClient."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._vision: VisionWorkerClient | None = None
        self._embedding: EmbeddingWorkerClient | None = None

    def get_vision_client(self, settings: Settings | None = None) -> VisionWorkerClient:
        cfg = settings if settings is not None else get_settings()
        with self._lock:
            if self._vision is None:
                approved = [cfg.upload_dir, cfg.evidence_dir, cfg.models_dir]
                self._vision = VisionWorkerClient(
                    cwd=BACKEND_ROOT,
                    model_path=cfg.yolo_model_path.strip(),
                    confidence_threshold=cfg.yolo_confidence_threshold,
                    iou_threshold=cfg.yolo_iou_threshold,
                    tracker=cfg.yolo_tracker,
                    default_imgsz=cfg.worker_yolo_imgsz,
                    approved_dirs=approved,
                    timeout_seconds=cfg.worker_request_timeout_seconds,
                    max_restarts=cfg.worker_max_restarts,
                )
            return self._vision

    def get_embedding_client(self, settings: Settings | None = None) -> EmbeddingWorkerClient:
        cfg = settings if settings is not None else get_settings()
        with self._lock:
            if self._embedding is None:
                self._embedding = EmbeddingWorkerClient(
                    cwd=BACKEND_ROOT,
                    model_name=cfg.embedding_model,
                    max_batch_size=cfg.worker_embedding_max_batch_size,
                    max_text_chars=cfg.worker_embedding_max_text_chars,
                    timeout_seconds=cfg.worker_embedding_timeout_seconds,
                    max_restarts=cfg.worker_max_restarts,
                )
            return self._embedding

    def peek_vision_status(self) -> dict[str, Any]:
        """Return non-invasive vision worker status without spawning a process."""
        with self._lock:
            client = self._vision
        if client is None:
            return {
                "status": "stopped",
                "worker_running": False,
                "pid": None,
                "model_loaded": False,
                "model_architecture": None,
                "device": None,
                "class_names": None,
                "capabilities": None,
                "last_error": None,
            }
        cached = client.cached_health or {}
        running = client.is_running
        return {
            **cached,
            "status": cached.get("status", "idle") if running else "stopped",
            "worker_running": running,
            "model_loaded": bool(running and cached.get("model_loaded", False)),
            "last_error": client.last_error or cached.get("last_error"),
        }

    def peek_embedding_status(self, settings: Settings | None = None) -> dict[str, Any]:
        """Return non-invasive embedding worker status without spawning a process."""
        cfg = settings if settings is not None else get_settings()
        with self._lock:
            client = self._embedding
        if client is None:
            return {
                "status": "stopped",
                "worker_running": False,
                "pid": None,
                "model_name": cfg.embedding_model,
                "model_loaded": False,
                "embedding_dim": None,
                "device": None,
                "last_error": None,
            }
        cached = client.cached_health or {}
        running = client.is_running
        return {
            **cached,
            "status": cached.get("status", "idle") if running else "stopped",
            "worker_running": running,
            "model_name": cached.get("model_name", cfg.embedding_model),
            "model_loaded": bool(running and cached.get("model_loaded", False)),
            "last_error": client.last_error or cached.get("last_error"),
        }

    def full_status(self, settings: Settings | None = None) -> dict[str, Any]:
        """Report combined status of both workers and FastAPI process import isolation."""
        loaded_forbidden = [m for m in _FORBIDDEN_API_MODULES if m in sys.modules]
        return {
            "vision": self.peek_vision_status(),
            "embedding": self.peek_embedding_status(settings),
            "api_process_isolation": {
                "faiss_in_api_process": True,
                "forbidden_torch_modules_loaded": loaded_forbidden,
                "isolated": len(loaded_forbidden) == 0,
            },
        }

    def shutdown_all(self) -> None:
        with self._lock:
            vision = self._vision
            embedding = self._embedding
            self._vision = None
            self._embedding = None

        if vision is not None:
            vision.shutdown()
        if embedding is not None:
            embedding.shutdown()
        logger.info("WorkerManager shutdown complete.")


worker_manager = WorkerManager()
