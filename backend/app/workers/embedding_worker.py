"""Isolated Sentence Transformers embedding worker (JSON Lines over stdin/stdout).

Run strictly as a separate OS subprocess:
    python -m app.workers.embedding_worker --model-name sentence-transformers/all-MiniLM-L6-v2

Hard isolation rules:
- May import: ``torch``, ``sentence_transformers``, ``numpy``.
- Must NEVER import: ``faiss``, ``ultralytics``, ``torchvision``, ``pymongo``, or ``fastapi``.
- All logs and HF progress chatter are redirected to ``stderr`` so ``stdout``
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
from typing import Any

import numpy as np

from app.workers.protocol import (
    ERR_EMBEDDING_ERROR,
    ERR_INVALID_REQUEST,
    ERR_MESSAGE_TOO_LARGE,
    ERR_UNSUPPORTED_OP,
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
    build_error_response,
    build_ok_response,
    encode_float32_matrix,
    sanitize_error_text,
)

_PROTOCOL_OUT = sys.stdout
logger = logging.getLogger("safesite.embedding_worker")


def _configure_stderr_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s | %(levelname)s | embedding_worker | %(message)s",
    )


def _send(payload: dict[str, Any]) -> None:
    line = json.dumps(payload, separators=(",", ":"))
    _PROTOCOL_OUT.write(line + "\n")
    _PROTOCOL_OUT.flush()


def _l2_normalize(arr: np.ndarray) -> np.ndarray:
    mat = np.asarray(arr, dtype=np.float32)
    if mat.ndim == 1:
        mat = mat.reshape(1, -1)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    safe_norms = np.where(norms == 0.0, 1.0, norms)
    return mat / safe_norms


class EmbeddingWorkerRuntime:
    """Lazy-loading Sentence Transformers encoder inside its own OS process."""

    def __init__(
        self,
        *,
        model_name: str,
        max_batch_size: int = 64,
        max_text_chars: int = 16000,
    ) -> None:
        self._model_name = model_name.strip() or "sentence-transformers/all-MiniLM-L6-v2"
        self._max_batch_size = max(1, max_batch_size)
        self._max_text_chars = max(1, max_text_chars)
        self._model: Any = None
        self._model_loaded = False
        self._embedding_dim: int | None = None
        self._device: str = "cpu"
        self._load_time_ms: float | None = None
        self._last_error: str | None = None

    def _ensure_loaded(self) -> Any:
        if self._model is not None and self._model_loaded:
            return self._model

        started = time.perf_counter()
        try:
            with contextlib.redirect_stdout(sys.stderr):
                import torch  # noqa: PLC0415
                from sentence_transformers import SentenceTransformer  # noqa: PLC0415

                self._device = "cuda" if torch.cuda.is_available() else "cpu"
                model = SentenceTransformer(self._model_name, device=self._device)
                dim = getattr(model, "get_sentence_embedding_dimension", lambda: None)()
                self._model = model
                self._model_loaded = True
                self._embedding_dim = int(dim) if dim is not None else None
                self._load_time_ms = round((time.perf_counter() - started) * 1000.0, 2)
                self._last_error = None
                logger.info(
                    "Loaded embedding model name=%s dim=%s device=%s load_ms=%.2f",
                    self._model_name,
                    self._embedding_dim,
                    self._device,
                    self._load_time_ms,
                )
                return model
        except Exception as exc:
            self._last_error = sanitize_error_text(
                f"Failed to load embedding model '{self._model_name}': {type(exc).__name__}"
            )
            raise RuntimeError(self._last_error) from exc

    def handle_health(self) -> dict[str, Any]:
        return {
            "status": "ready" if self._model_loaded else "idle",
            "protocol_version": PROTOCOL_VERSION,
            "worker": "embedding",
            "pid": os.getpid(),
            "model_name": self._model_name,
            "model_loaded": self._model_loaded,
            "embedding_dim": self._embedding_dim,
            "device": self._device if self._model_loaded else None,
            "load_time_ms": self._load_time_ms,
            "last_error": self._last_error,
            "forbidden_modules_loaded": [
                m for m in ("faiss", "ultralytics", "pymongo", "fastapi") if m in sys.modules
            ],
        }

    def handle_encode(self, payload: dict[str, Any]) -> dict[str, Any]:
        texts = payload.get("texts")
        if not isinstance(texts, list):
            raise ValueError("'texts' must be a list of strings.")
        if len(texts) == 0:
            return {
                "embeddings_b64": "",
                "rows": 0,
                "cols": 0,
                "count": 0,
                "model_name": self._model_name,
                "device": self._device if self._model_loaded else None,
                "latency_ms": 0.0,
                "model_load_ms": self._load_time_ms,
            }
        if len(texts) > self._max_batch_size:
            raise ValueError(
                f"Batch size {len(texts)} exceeds maximum allowed {self._max_batch_size}."
            )

        cleaned: list[str] = []
        for idx, item in enumerate(texts):
            if not isinstance(item, str):
                raise ValueError(f"Item at index {idx} must be a string.")
            if len(item) > self._max_text_chars:
                raise ValueError(
                    f"Text at index {idx} exceeds max length {self._max_text_chars} characters."
                )
            cleaned.append(item)

        batch_size = max(1, min(self._max_batch_size, int(payload.get("batch_size", len(cleaned)))))
        model = self._ensure_loaded()

        t0 = time.perf_counter()
        with contextlib.redirect_stdout(sys.stderr):
            raw = model.encode(
                cleaned,
                batch_size=batch_size,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        normalized = _l2_normalize(raw)
        if not np.all(np.isfinite(normalized)):
            raise RuntimeError("Embedding model produced non-finite values.")
        if self._embedding_dim is None and normalized.ndim == 2:
            self._embedding_dim = int(normalized.shape[1])
        elif self._embedding_dim is not None and normalized.shape[1] != self._embedding_dim:
            raise RuntimeError(
                f"Embedding dimension mismatch: expected {self._embedding_dim}, "
                f"got {normalized.shape[1]}."
            )

        data_b64, rows, cols = encode_float32_matrix(normalized)
        return {
            "embeddings_b64": data_b64,
            "rows": rows,
            "cols": cols,
            "count": len(cleaned),
            "model_name": self._model_name,
            "device": self._device,
            "latency_ms": latency_ms,
            "model_load_ms": self._load_time_ms,
        }

    def shutdown(self) -> dict[str, Any]:
        self._model = None
        self._model_loaded = False
        logger.info("Embedding worker shutting down cleanly.")
        return {"status": "shutdown", "pid": os.getpid()}


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SafeSite AI isolated embedding worker")
    parser.add_argument(
        "--model-name",
        default="sentence-transformers/all-MiniLM-L6-v2",
        help="Sentence Transformers model name",
    )
    parser.add_argument("--max-batch-size", type=int, default=64)
    parser.add_argument("--max-text-chars", type=int, default=16000)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _configure_stderr_logging()
    args = _parse_args(argv)
    runtime = EmbeddingWorkerRuntime(
        model_name=args.model_name,
        max_batch_size=args.max_batch_size,
        max_text_chars=args.max_text_chars,
    )
    logger.info("Embedding worker started pid=%s model=%s", os.getpid(), args.model_name)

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
            elif op == "encode":
                _send(build_ok_response(req_id, runtime.handle_encode(payload)))
            elif op == "shutdown":
                _send(build_ok_response(req_id, runtime.shutdown()))
                return 0
            else:
                _send(build_error_response(req_id, ERR_UNSUPPORTED_OP, f"Unsupported op: {op}"))
        except ValueError as exc:
            _send(build_error_response(req_id, ERR_INVALID_REQUEST, sanitize_error_text(str(exc))))
        except Exception as exc:
            logger.exception("Embedding worker operation failed op=%s", op)
            _send(
                build_error_response(
                    req_id,
                    ERR_EMBEDDING_ERROR,
                    sanitize_error_text(f"{type(exc).__name__}: {exc}"),
                )
            )

    runtime.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
