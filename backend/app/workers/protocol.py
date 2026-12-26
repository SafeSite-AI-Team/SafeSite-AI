"""Shared JSON-Lines IPC protocol and strict safety helpers for worker processes.

This module uses only the Python standard library and NumPy (no ``torch``,
``faiss``, ``ultralytics``, ``sentence_transformers``, ``pymongo``, or FastAPI).
"""

from __future__ import annotations

import base64
import os
import uuid
from pathlib import Path
from typing import Any

import numpy as np

PROTOCOL_VERSION = "1.0"
MAX_MESSAGE_BYTES = 16 * 1024 * 1024  # 16 MiB hard ceiling per protocol line.

# Error codes exchanged over the worker IPC protocol.
ERR_INVALID_REQUEST = "invalid_request"
ERR_UNSUPPORTED_OP = "unsupported_op"
ERR_PATH_REJECTED = "path_rejected"
ERR_MODEL_NOT_CONFIGURED = "model_not_configured"
ERR_MODEL_LOAD_ERROR = "model_load_error"
ERR_INFERENCE_ERROR = "inference_error"
ERR_EMBEDDING_ERROR = "embedding_error"
ERR_WORKER_UNAVAILABLE = "worker_unavailable"
ERR_WORKER_TIMEOUT = "worker_timeout"
ERR_WORKER_CRASHED = "worker_crashed"
ERR_MESSAGE_TOO_LARGE = "message_too_large"

# Allowlist of OS/runtime env vars passed to worker subprocesses.
# Explicitly excludes MONGODB_URI, JWT_SECRET_KEY, CAMERA_ENCRYPTION_KEY,
# GROQ_API_KEY, ADMIN_BOOTSTRAP_PASSWORD, and KMP_DUPLICATE_LIB_OK.
_ALLOWED_ENV_KEYS = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "COMSPEC",
        "WINDIR",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "HOME",
        "LOCALAPPDATA",
        "APPDATA",
        "HF_HOME",
        "HF_HUB_CACHE",
        "HUGGINGFACE_HUB_CACHE",
        "TRANSFORMERS_CACHE",
        "YOLO_CONFIG_DIR",
        "OPENCV_FFMPEG_LOGLEVEL",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "PYTHONUTF8",
        "PYTHONIOENCODING",
    }
)


def build_sanitized_worker_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Construct a minimal environment dict containing zero application secrets."""
    env: dict[str, str] = {}
    for key, value in os.environ.items():
        if key.upper() in _ALLOWED_ENV_KEYS:
            env[key] = value
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")
    if extra:
        for key, value in extra.items():
            if key.upper() == "KMP_DUPLICATE_LIB_OK":
                raise ValueError("KMP_DUPLICATE_LIB_OK is forbidden by SafeSite AI policy.")
            env[key] = value
    return env


def build_request(
    op: str,
    payload: dict[str, Any] | None = None,
    *,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Build a versioned IPC request envelope."""
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id or f"req_{uuid.uuid4().hex}",
        "op": op,
        "payload": payload or {},
    }


def build_ok_response(request_id: str, data: dict[str, Any]) -> dict[str, Any]:
    """Build a versioned IPC success response."""
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "ok": True,
        "data": data,
    }


def build_error_response(
    request_id: str,
    error_code: str,
    message: str,
) -> dict[str, Any]:
    """Build a versioned IPC structured error response (no tracebacks or secrets)."""
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "ok": False,
        "error": {
            "code": error_code,
            "message": message[:500],
        },
    }


def validate_contained_path(raw_path: str, approved_dirs: list[Path]) -> Path:
    """Resolve ``raw_path`` and verify it resides strictly inside ``approved_dirs``.

    Rejects empty paths, null bytes, non-existent files, and directory traversal.
    """
    if not raw_path or "\x00" in raw_path:
        raise ValueError("File path is empty or contains invalid characters.")
    if not approved_dirs:
        raise ValueError("No approved directories configured for worker file access.")

    target = Path(raw_path).resolve()
    for base_dir in approved_dirs:
        resolved_base = base_dir.resolve()
        if resolved_base in target.parents:
            if not target.is_file():
                raise ValueError(f"Requested file does not exist: {target.name}")
            return target

    raise ValueError("Requested path is outside approved storage directories.")


def encode_float32_matrix(vectors: np.ndarray) -> tuple[str, int, int]:
    """Serialize a finite 2D float32 array as compact base64 bytes."""
    arr = np.ascontiguousarray(vectors, dtype=np.float32)
    if arr.size == 0:
        return "", 0, 0
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D embedding matrix, got shape {arr.shape}.")
    if not np.all(np.isfinite(arr)):
        raise ValueError("Embedding matrix contains NaN or infinite values.")
    raw_bytes = arr.astype("<f4", copy=False).tobytes()
    return base64.b64encode(raw_bytes).decode("ascii"), int(arr.shape[0]), int(arr.shape[1])


def decode_float32_matrix(data_b64: str, rows: int, cols: int) -> np.ndarray:
    """Deserialize and strictly validate a base64-encoded float32 embedding matrix."""
    if rows < 0 or cols < 0:
        raise ValueError("Embedding dimensions must be non-negative.")
    if rows == 0 or cols == 0:
        return np.empty((0, 0), dtype=np.float32)
    try:
        raw_bytes = base64.b64decode(data_b64.encode("ascii"), validate=True)
    except Exception as exc:
        raise ValueError("Embedding payload is not valid base64.") from exc

    expected_bytes = rows * cols * 4
    if len(raw_bytes) != expected_bytes:
        raise ValueError(
            f"Embedding byte length mismatch: expected {expected_bytes}, got {len(raw_bytes)}."
        )
    arr = np.frombuffer(raw_bytes, dtype="<f4").reshape((rows, cols)).copy().astype(np.float32)
    if not np.all(np.isfinite(arr)):
        raise ValueError("Decoded embedding matrix contains NaN or infinite values.")
    return arr


def sanitize_error_text(text: str, *, max_len: int = 300) -> str:
    """Strip newlines and clamp error messages before logging or returning to APIs."""
    cleaned = " ".join(str(text).splitlines()).strip()
    return cleaned[:max_len]
