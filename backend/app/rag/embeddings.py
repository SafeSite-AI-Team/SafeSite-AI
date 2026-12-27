"""Configurable embedding providers: Sentence Transformers (local) and FastEmbed ONNX (free tier).

Embeddings are L2-normalized so inner product / dot-product search equals cosine
similarity. Uses ``sentence-transformers`` in an isolated worker when installed,
or lightweight ONNX-based ``fastembed`` (zero PyTorch) on low-memory hosts such
as Render Free (512 MB RAM).
"""

from __future__ import annotations

import base64
import importlib.util
import logging
import threading
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from app.core.config import Settings

logger = logging.getLogger(__name__)

_FASTEMBED_SINGLETONS: dict[tuple[str, str], FastEmbedEmbedder] = {}
_FASTEMBED_SINGLETON_LOCK = threading.Lock()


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


def encode_embedding_b64(vector: np.ndarray) -> str:
    """Serialize a 1D float32 embedding vector into compact little-endian base64."""
    arr = np.ascontiguousarray(np.asarray(vector, dtype="<f4").reshape(-1))
    return base64.b64encode(arr.tobytes()).decode("ascii")


def decode_embedding_b64(encoded: Any, *, expected_dim: int | None = None) -> np.ndarray | None:
    """Decode a base64 float32 embedding vector, returning None if malformed."""
    if not isinstance(encoded, str) or not encoded:
        return None
    try:
        raw = base64.b64decode(encoded.encode("ascii"), validate=True)
    except Exception:
        return None
    if not raw or len(raw) % 4 != 0:
        return None
    vec = np.frombuffer(raw, dtype="<f4").astype(np.float32, copy=True)
    if expected_dim is not None and vec.shape[0] != expected_dim:
        return None
    if not np.all(np.isfinite(vec)):
        return None
    return vec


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


class FastEmbedEmbedder:
    """Memory-conscious ONNX Runtime embedder via ``fastembed`` (zero PyTorch).

    Designed for 512 MB RAM environments (e.g. Render Free): uses a single ONNX
    thread, disables the CPU memory arena when supported, and embeds in small
    bounded batches.
    """

    def __init__(
        self,
        model_name: str,
        *,
        cache_dir: Path | None = None,
        threads: int = 1,
        batch_size: int = 2,
    ) -> None:
        self._model_name = model_name.strip() or "sentence-transformers/all-MiniLM-L6-v2"
        self._cache_dir = str(cache_dir) if cache_dir is not None else None
        self._threads = max(1, int(threads))
        self._batch_size = max(1, int(batch_size))
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from fastembed import TextEmbedding  # type: ignore[import-not-found]
            except ImportError as exc:
                raise EmbeddingUnavailableError(
                    "The 'fastembed' package is not installed. "
                    "Install fastembed or sentence-transformers to generate embeddings."
                ) from exc

            kwargs: dict[str, Any] = {
                "model_name": self._model_name,
                "threads": self._threads,
            }
            if self._cache_dir:
                Path(self._cache_dir).mkdir(parents=True, exist_ok=True)
                kwargs["cache_dir"] = self._cache_dir

            try:
                try:
                    model = TextEmbedding(**kwargs, enable_cpu_mem_arena=False)
                except TypeError:
                    model = TextEmbedding(**kwargs)
            except Exception as exc:
                raise EmbeddingUnavailableError(
                    f"Failed to load FastEmbed ONNX model '{self._model_name}': "
                    f"{type(exc).__name__}"
                ) from exc

            self._model = model
            logger.info(
                "Loaded FastEmbed ONNX embedding model.",
                extra={"embedding_model": self._model_name, "threads": self._threads},
            )
            return self._model

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Compute L2-normalized float32 embeddings in small memory-safe batches."""
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        model = self._ensure_model()
        with self._lock:
            rows = list(model.embed(texts, batch_size=self._batch_size))
        if not rows:
            return np.empty((0, 0), dtype=np.float32)
        return normalize_vectors(np.asarray(rows, dtype=np.float32))


def get_fastembed_singleton(settings: Settings) -> FastEmbedEmbedder:
    """Return a cached singleton ``FastEmbedEmbedder`` to avoid duplicate ONNX sessions."""
    model_name = settings.embedding_model.strip() or "sentence-transformers/all-MiniLM-L6-v2"
    cache_dir = (settings.models_dir / "fastembed").resolve()
    key = (model_name, str(cache_dir))
    with _FASTEMBED_SINGLETON_LOCK:
        instance = _FASTEMBED_SINGLETONS.get(key)
        if instance is None:
            instance = FastEmbedEmbedder(
                model_name=model_name,
                cache_dir=cache_dir,
                threads=1,
                batch_size=2,
            )
            _FASTEMBED_SINGLETONS[key] = instance
        return instance


def inspect_embedding_status(
    settings: Settings,
    *,
    worker_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return truthful embedding runtime status without importing Torch or ONNX."""
    st_installed = importlib.util.find_spec("sentence_transformers") is not None
    fe_installed = importlib.util.find_spec("fastembed") is not None
    w = worker_status or {}
    worker_running = bool(w.get("worker_running", False))
    worker_model_loaded = bool(w.get("model_loaded", False))

    if st_installed:
        return {
            "embedding_model": settings.embedding_model,
            "embedding_backend": "sentence_transformers",
            "sentence_transformers_installed": True,
            "fastembed_installed": fe_installed,
            "ready": True,
            "worker_running": worker_running,
            "model_loaded": worker_model_loaded,
            "embedding_dim": w.get("embedding_dim"),
            "device": w.get("device"),
            "last_error": w.get("last_error"),
            "isolated_worker": True,
            "message": (
                "Embedding worker ready (model loaded in isolated process)."
                if worker_model_loaded
                else (
                    "Sentence Transformers runtime installed; "
                    "isolated embedding worker spawns lazily on first use."
                )
            ),
        }

    if fe_installed:
        model_name = settings.embedding_model.strip() or "sentence-transformers/all-MiniLM-L6-v2"
        cache_dir = str((settings.models_dir / "fastembed").resolve())
        with _FASTEMBED_SINGLETON_LOCK:
            singleton = _FASTEMBED_SINGLETONS.get((model_name, cache_dir))
        fe_loaded = bool(singleton is not None and singleton.is_loaded)
        return {
            "embedding_model": model_name,
            "embedding_backend": "fastembed_onnx",
            "sentence_transformers_installed": False,
            "fastembed_installed": True,
            "ready": True,
            "worker_running": False,
            "model_loaded": fe_loaded,
            "embedding_dim": 384 if fe_loaded and "MiniLM-L6" in model_name else None,
            "device": "cpu (onnx)",
            "last_error": None,
            "isolated_worker": False,
            "message": (
                "FastEmbed ONNX runtime ready (all-MiniLM-L6-v2 loaded, no PyTorch)."
                if fe_loaded
                else (
                    "FastEmbed ONNX runtime installed (no PyTorch); "
                    "model loads lazily on first embed or rebuild."
                )
            ),
        }

    return {
        "embedding_model": settings.embedding_model,
        "embedding_backend": "none",
        "sentence_transformers_installed": False,
        "fastembed_installed": False,
        "ready": False,
        "worker_running": False,
        "model_loaded": False,
        "embedding_dim": None,
        "device": None,
        "last_error": None,
        "isolated_worker": True,
        "message": "Neither 'sentence-transformers' nor 'fastembed' is installed.",
    }
