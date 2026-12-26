"""Thread-safe subprocess IPC clients for vision and embedding workers.

Runs inside the main FastAPI process and uses ONLY stdlib + NumPy (never imports
``torch``, ``torchvision``, ``ultralytics``, or ``sentence_transformers``).
"""

from __future__ import annotations

import collections
import json
import logging
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from app.core.metrics import record_rag_embedding
from app.workers.protocol import (
    ERR_WORKER_CRASHED,
    ERR_WORKER_TIMEOUT,
    ERR_WORKER_UNAVAILABLE,
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
    build_request,
    build_sanitized_worker_env,
    decode_float32_matrix,
    sanitize_error_text,
)

logger = logging.getLogger(__name__)


class WorkerClientError(RuntimeError):
    """Base error raised when interacting with an isolated worker subprocess."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SubprocessWorkerClient:
    """Manages one dedicated subprocess speaking JSON Lines over stdin/stdout."""

    def __init__(
        self,
        *,
        name: str,
        module: str,
        args: list[str],
        cwd: Path,
        default_timeout_seconds: float = 60.0,
        max_restarts: int = 3,
        extra_env: dict[str, str] | None = None,
    ) -> None:
        self._name = name
        self._module = module
        self._args = list(args)
        self._cwd = cwd
        self._default_timeout = default_timeout_seconds
        self._max_restarts = max(0, max_restarts)
        self._extra_env = dict(extra_env or {})

        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._stderr_tail: collections.deque[str] = collections.deque(maxlen=40)
        self._restart_count = 0
        self._has_spawned = False
        self._last_error: str | None = None
        self._last_startup_ms: float | None = None
        self._cached_health: dict[str, Any] | None = None
        self._closing = False

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self.is_running and self._proc is not None else None

    @property
    def restart_count(self) -> int:
        return self._restart_count

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def last_startup_ms(self) -> float | None:
        return self._last_startup_ms

    @property
    def cached_health(self) -> dict[str, Any] | None:
        return dict(self._cached_health) if self._cached_health is not None else None

    def _drain_stderr(self, stream: Any) -> None:
        try:
            for line in stream:
                cleaned = sanitize_error_text(line, max_len=240)
                if cleaned:
                    self._stderr_tail.append(cleaned)
        except Exception:
            pass

    def _spawn_locked(self) -> None:
        if self._closing:
            raise WorkerClientError(
                ERR_WORKER_UNAVAILABLE, f"{self._name} worker is shutting down."
            )

        if self._has_spawned:
            if self._restart_count >= self._max_restarts:
                raise WorkerClientError(
                    ERR_WORKER_UNAVAILABLE,
                    f"{self._name} worker exceeded max restart limit ({self._max_restarts}).",
                )
            self._restart_count += 1
        self._proc = None

        cmd = [sys.executable, "-m", self._module, *self._args]
        t0 = time.perf_counter()
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(self._cwd),
                env=build_sanitized_worker_env(self._extra_env),
                text=True,
                encoding="utf-8",
                bufsize=1,
            )
        except Exception as exc:
            self._last_error = sanitize_error_text(
                f"Failed to start {self._name} worker: {type(exc).__name__}"
            )
            raise WorkerClientError(ERR_WORKER_UNAVAILABLE, self._last_error) from exc

        self._proc = proc
        self._has_spawned = True
        self._stderr_tail.clear()
        self._last_startup_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if proc.stderr is not None:
            t = threading.Thread(
                target=self._drain_stderr,
                args=(proc.stderr,),
                name=f"{self._name}-stderr",
                daemon=True,
            )
            t.start()
        logger.info(
            "Spawned isolated worker process.",
            extra={"worker": self._name, "pid": proc.pid, "restart_count": self._restart_count},
        )

    def _terminate_proc_locked(self, *, force_after_sec: float = 2.0) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=force_after_sec)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
            except Exception:
                pass
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except Exception:
                pass

    def _readline_with_timeout(self, stdout: Any, timeout: float) -> str:
        result_q: queue.Queue[str | None] = queue.Queue(maxsize=1)

        def _reader() -> None:
            try:
                result_q.put(stdout.readline())
            except Exception:
                result_q.put(None)

        reader = threading.Thread(target=_reader, name=f"{self._name}-stdout", daemon=True)
        reader.start()
        try:
            line = result_q.get(timeout=timeout)
        except queue.Empty as exc:
            raise WorkerClientError(
                ERR_WORKER_TIMEOUT,
                f"{self._name} worker timed out after {timeout:.1f}s.",
            ) from exc
        if line is None or line == "":
            raise WorkerClientError(
                ERR_WORKER_CRASHED,
                f"{self._name} worker exited unexpectedly.",
            )
        return line

    def request(
        self,
        op: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
        auto_start: bool = True,
    ) -> dict[str, Any]:
        """Send one serialized request to the worker and return its validated ``data`` dict."""
        effective_timeout = timeout if timeout is not None else self._default_timeout
        envelope = build_request(op, payload)
        encoded = json.dumps(envelope, separators=(",", ":")) + "\n"
        if len(encoded.encode("utf-8")) > MAX_MESSAGE_BYTES:
            raise WorkerClientError("message_too_large", "Worker request exceeds size ceiling.")

        with self._lock:
            if not self.is_running:
                if not auto_start:
                    raise WorkerClientError(
                        ERR_WORKER_UNAVAILABLE, f"{self._name} worker is not running."
                    )
                self._spawn_locked()

            proc = self._proc
            if proc is None or proc.stdin is None or proc.stdout is None:
                raise WorkerClientError(
                    ERR_WORKER_UNAVAILABLE, f"{self._name} worker pipes closed."
                )

            try:
                proc.stdin.write(encoded)
                proc.stdin.flush()
                raw_line = self._readline_with_timeout(proc.stdout, effective_timeout)
            except WorkerClientError as exc:
                self._last_error = exc.message
                if exc.code in (ERR_WORKER_TIMEOUT, ERR_WORKER_CRASHED):
                    self._terminate_proc_locked()
                raise
            except Exception as exc:
                msg = sanitize_error_text(f"{self._name} IPC write failed: {type(exc).__name__}")
                self._last_error = msg
                self._terminate_proc_locked()
                raise WorkerClientError(ERR_WORKER_CRASHED, msg) from exc

            if len(raw_line.encode("utf-8")) > MAX_MESSAGE_BYTES:
                self._terminate_proc_locked()
                raise WorkerClientError("message_too_large", "Worker response exceeds size limit.")

            try:
                response = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                self._last_error = f"{self._name} worker returned invalid JSON."
                self._terminate_proc_locked()
                raise WorkerClientError(ERR_WORKER_CRASHED, self._last_error) from exc

            if response.get("protocol_version") != PROTOCOL_VERSION:
                raise WorkerClientError(
                    ERR_WORKER_CRASHED,
                    f"{self._name} worker protocol version mismatch.",
                )
            if response.get("request_id") != envelope["request_id"]:
                raise WorkerClientError(
                    ERR_WORKER_CRASHED,
                    f"{self._name} worker response request_id mismatch.",
                )

            if not response.get("ok"):
                err = response.get("error") or {}
                code = str(err.get("code", "worker_error"))
                message = sanitize_error_text(str(err.get("message", "Worker operation failed.")))
                self._last_error = message
                raise WorkerClientError(code, message)

            data = response.get("data")
            if not isinstance(data, dict):
                raise WorkerClientError(
                    ERR_WORKER_CRASHED, f"{self._name} worker returned non-dict data."
                )

            if op == "health":
                self._cached_health = dict(data)
            return data

    def health(self, *, auto_start: bool = False, timeout: float = 15.0) -> dict[str, Any]:
        """Query live health from the worker if running (or spawn when ``auto_start=True``)."""
        if not self.is_running and not auto_start:
            return {
                "status": "stopped",
                "worker_running": False,
                "pid": None,
                "model_loaded": False,
                "restart_count": self._restart_count,
                "last_error": self._last_error,
            }
        data = self.request("health", timeout=timeout, auto_start=auto_start)
        return {
            **data,
            "worker_running": self.is_running,
            "restart_count": self._restart_count,
            "startup_ms": self._last_startup_ms,
        }

    def shutdown(self, *, timeout: float = 5.0) -> None:
        """Gracefully shut down the worker subprocess and release all pipes."""
        with self._lock:
            self._closing = True
            proc = self._proc
            if proc is None or proc.poll() is not None:
                self._terminate_proc_locked()
                return
            try:
                if proc.stdin is not None and proc.stdout is not None:
                    req = build_request("shutdown")
                    proc.stdin.write(json.dumps(req, separators=(",", ":")) + "\n")
                    proc.stdin.flush()
                    self._readline_with_timeout(proc.stdout, timeout)
            except Exception:
                pass
            finally:
                self._terminate_proc_locked()
                logger.info("Worker subprocess shut down.", extra={"worker": self._name})


class VisionWorkerClient:
    """High-level client wrapping the isolated YOLO26n + ByteTrack vision worker."""

    def __init__(
        self,
        *,
        cwd: Path,
        model_path: str,
        confidence_threshold: float,
        iou_threshold: float,
        tracker: str,
        default_imgsz: int,
        approved_dirs: list[Path],
        timeout_seconds: float = 300.0,
        max_restarts: int = 3,
    ) -> None:
        args = [
            "--model-path",
            model_path,
            "--confidence",
            str(confidence_threshold),
            "--iou",
            str(iou_threshold),
            "--tracker",
            tracker,
            "--imgsz",
            str(default_imgsz),
        ]
        for approved in approved_dirs:
            args.extend(["--approved-dir", str(approved)])
        self._client = SubprocessWorkerClient(
            name="vision",
            module="app.workers.vision_worker",
            args=args,
            cwd=cwd,
            default_timeout_seconds=timeout_seconds,
            max_restarts=max_restarts,
        )

    @property
    def is_running(self) -> bool:
        return self._client.is_running

    @property
    def last_error(self) -> str | None:
        return self._client.last_error

    @property
    def cached_health(self) -> dict[str, Any] | None:
        return self._client.cached_health

    def health(self, *, auto_start: bool = False, timeout: float = 15.0) -> dict[str, Any]:
        return self._client.health(auto_start=auto_start, timeout=timeout)

    def detect_image(
        self,
        *,
        image_path: Path,
        confidence_threshold: float | None = None,
        iou_threshold: float | None = None,
        imgsz: int | None = None,
        timeout: float = 60.0,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"image_path": str(image_path)}
        if confidence_threshold is not None:
            payload["confidence_threshold"] = confidence_threshold
        if iou_threshold is not None:
            payload["iou_threshold"] = iou_threshold
        if imgsz is not None:
            payload["imgsz"] = imgsz
        return self._client.request("detect_image", payload, timeout=timeout)

    def process_video(
        self,
        *,
        video_path: Path,
        frame_interval: int = 5,
        confidence_threshold: float | None = None,
        enable_tracking: bool = True,
        max_frames: int | None = None,
        imgsz: int | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "video_path": str(video_path),
            "frame_interval": frame_interval,
            "enable_tracking": enable_tracking,
        }
        if confidence_threshold is not None:
            payload["confidence_threshold"] = confidence_threshold
        if max_frames is not None:
            payload["max_frames"] = max_frames
        if imgsz is not None:
            payload["imgsz"] = imgsz
        result = self._client.request("process_video", payload, timeout=timeout)
        # Keep cached health fresh after lazy load inside worker.
        self._client._cached_health = {  # noqa: SLF001
            "status": "ready",
            "worker": "vision",
            "pid": self._client.pid,
            "model_loaded": True,
            "model_file": result.get("model_name"),
            "model_architecture": result.get("model_architecture"),
            "device": result.get("device"),
            "class_names": (result.get("capabilities") or {}).get("class_names"),
            "capabilities": result.get("capabilities"),
            "load_time_ms": (result.get("stats") or {}).get("model_load_ms"),
            "last_error": None,
        }
        return result

    def shutdown(self) -> None:
        self._client.shutdown()


class EmbeddingWorkerClient:
    """High-level client wrapping the isolated Sentence Transformers worker."""

    def __init__(
        self,
        *,
        cwd: Path,
        model_name: str,
        max_batch_size: int = 64,
        max_text_chars: int = 16000,
        timeout_seconds: float = 180.0,
        max_restarts: int = 3,
    ) -> None:
        self._model_name = model_name
        self._max_batch_size = max(1, max_batch_size)
        args = [
            "--model-name",
            model_name,
            "--max-batch-size",
            str(self._max_batch_size),
            "--max-text-chars",
            str(max_text_chars),
        ]
        self._client = SubprocessWorkerClient(
            name="embedding",
            module="app.workers.embedding_worker",
            args=args,
            cwd=cwd,
            default_timeout_seconds=timeout_seconds,
            max_restarts=max_restarts,
        )

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def is_running(self) -> bool:
        return self._client.is_running

    @property
    def last_error(self) -> str | None:
        return self._client.last_error

    @property
    def cached_health(self) -> dict[str, Any] | None:
        return self._client.cached_health

    def health(self, *, auto_start: bool = False, timeout: float = 15.0) -> dict[str, Any]:
        return self._client.health(auto_start=auto_start, timeout=timeout)

    def encode_batch(self, texts: list[str], *, batch_size: int | None = None) -> dict[str, Any]:
        if not texts:
            return {
                "embeddings": np.empty((0, 0), dtype=np.float32),
                "rows": 0,
                "cols": 0,
                "count": 0,
                "latency_ms": 0.0,
                "model_load_ms": None,
                "device": None,
            }

        chunks_out: list[np.ndarray] = []
        total_latency = 0.0
        last_meta: dict[str, Any] = {}
        eff_batch = max(1, min(self._max_batch_size, batch_size or self._max_batch_size))

        for start in range(0, len(texts), self._max_batch_size):
            slice_texts = texts[start : start + self._max_batch_size]
            res = self._client.request(
                "encode",
                {"texts": slice_texts, "batch_size": eff_batch},
            )
            mat = decode_float32_matrix(
                str(res.get("embeddings_b64", "")),
                int(res.get("rows", 0)),
                int(res.get("cols", 0)),
            )
            if mat.shape[0] != len(slice_texts):
                raise WorkerClientError(
                    ERR_WORKER_CRASHED,
                    f"Embedding row count mismatch: "
                    f"expected {len(slice_texts)}, got {mat.shape[0]}.",
                )
            chunks_out.append(mat)
            total_latency += float(res.get("latency_ms", 0.0))
            last_meta = res

        combined = np.vstack(chunks_out) if len(chunks_out) > 1 else chunks_out[0]
        record_rag_embedding(total_latency / 1000.0)
        self._client._cached_health = {  # noqa: SLF001
            "status": "ready",
            "worker": "embedding",
            "pid": self._client.pid,
            "model_name": last_meta.get("model_name", self._model_name),
            "model_loaded": True,
            "embedding_dim": int(combined.shape[1]) if combined.ndim == 2 else None,
            "device": last_meta.get("device"),
            "load_time_ms": last_meta.get("model_load_ms"),
            "last_error": None,
        }
        return {
            "embeddings": combined,
            "rows": int(combined.shape[0]),
            "cols": int(combined.shape[1]),
            "count": len(texts),
            "latency_ms": round(total_latency, 2),
            "model_load_ms": last_meta.get("model_load_ms"),
            "device": last_meta.get("device"),
        }

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        return self.encode_batch(texts)["embeddings"]

    def shutdown(self) -> None:
        self._client.shutdown()
