"""Configurable embedding provider backed by Sentence Transformers (all-MiniLM-L6-v2).

Embeddings are L2-normalized so inner product search in FAISS equals cosine similarity.
Reports truthful unavailability when ``sentence-transformers`` is not installed.
"""

from __future__ import annotations

import importlib.util
import logging
import threading
from typing import Any, Protocol

import numpy as np

from app.core.config import Settings

logger = logging.getLogger(__name__)


class EmbeddingUnavailableError(RuntimeError):
    """Raised when the embedding model dependency cannot be loaded."""


class EmbeddingProvider(Protocol):
    """Protocol implemented by ``SentenceTransformerEmbedder`` and test doubles."""

    @property
    def model_name(self) -> str: ...

    def embed_texts(self, texts: list[str]) -> np.ndarray: ...


def normalize_vectors(vectors: np.ndarray) -> np.ndarray:
    """Return float32 L2-normalized 2D matrix safe against zero-norm vectors."""
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe_norms = np.where(norms == 0.0, 1.0, norms)
    return arr / safe_norms


class SentenceTransformerEmbedder:
    """Lazy-loading local Sentence Transformers embedder."""

    def __init__(self, model_name: str) -> None:
        self._model_name = model_name.strip() or "sentence-transformers/all-MiniLM-L6-v2"
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise EmbeddingUnavailableError(
                    "The 'sentence-transformers' package is not installed. "
                    "Install it to generate real local embeddings."
                ) from exc

            try:
                model = SentenceTransformer(self._model_name)
            except Exception as exc:
                raise EmbeddingUnavailableError(
                    f"Failed to load embedding model '{self._model_name}': {type(exc).__name__}"
                ) from exc

            self._model = model
            logger.info(
                "Loaded SentenceTransformer embedding model.",
                extra={"embedding_model": self._model_name},
            )
            return self._model

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Compute L2-normalized float32 embeddings for ``texts``."""
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        model = self._ensure_model()
        raw = model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return normalize_vectors(raw)


class WorkerEmbeddingProvider:
    """FastAPI-side ``EmbeddingProvider`` delegating to the isolated embedding worker.

    Guarantees ``torch`` and ``sentence_transformers`` are never imported inside
    the FastAPI main process alongside ``faiss-cpu``.
    """

    def __init__(self, worker_client: Any) -> None:
        self._client = worker_client

    @property
    def model_name(self) -> str:
        return str(self._client.model_name)

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        from app.workers.clients import WorkerClientError  # noqa: PLC0415

        try:
            res = self._client.encode_batch(texts)
        except WorkerClientError as exc:
            raise EmbeddingUnavailableError(f"Embedding worker unavailable: {exc.message}") from exc
        return normalize_vectors(res["embeddings"])


def inspect_embedding_status(
    settings: Settings,
    *,
    worker_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return truthful status for the isolated embedding runtime without importing Torch."""
    installed = importlib.util.find_spec("sentence_transformers") is not None
    w = worker_status or {}
    worker_running = bool(w.get("worker_running", False))
    model_loaded = bool(w.get("model_loaded", False))
    return {
        "embedding_model": settings.embedding_model,
        "sentence_transformers_installed": installed,
        "ready": installed,
        "worker_running": worker_running,
        "model_loaded": model_loaded,
        "embedding_dim": w.get("embedding_dim"),
        "device": w.get("device"),
        "last_error": w.get("last_error"),
        "isolated_worker": True,
        "message": (
            "Embedding worker ready (model loaded in isolated process)."
            if model_loaded
            else (
                (
                    "Sentence Transformers runtime installed; "
                    "isolated embedding worker spawns lazily on first use."
                )
                if installed
                else "The 'sentence-transformers' package is not installed."
            )
        ),
    }
