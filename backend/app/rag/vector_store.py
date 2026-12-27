"""Thread-safe, atomically persisted FAISS CPU vector store.

Stores L2-normalized embeddings in ``IndexIDMap2(IndexFlatIP)`` so inner product
equals cosine similarity and individual chunk vector IDs can be safely added or
removed without full rebuilds. A paired ``.meta.json`` sidecar maps integer FAISS
vector IDs to MongoDB ``chunk_id`` and ``document_id`` entries.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.core.metrics import set_faiss_vector_count
from app.rag.embeddings import decode_embedding_b64, normalize_vectors

logger = logging.getLogger(__name__)


class VectorStoreError(RuntimeError):
    """Raised when the FAISS index is unavailable, corrupted, or dimension-mismatched."""


@dataclass(frozen=True, slots=True)
class VectorSearchHit:
    """Single semantic retrieval match returned by ``FAISSVectorStore.search``."""

    vector_id: int
    chunk_id: str
    document_id: str
    score: float


def _import_faiss():
    try:
        import faiss  # type: ignore[import-not-found]
    except ModuleNotFoundError as exc:
        raise VectorStoreError("The 'faiss-cpu' package is not installed.") from exc
    except ImportError as exc:
        raise VectorStoreError(f"Failed to load 'faiss-cpu' native library: {exc}") from exc
    return faiss


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)


class FAISSVectorStore:
    """Manages a persistent FAISS index and its sidecar chunk-ID mapping."""

    def __init__(self, index_path: Path, meta_path: Path | None = None) -> None:
        self._index_path = index_path
        self._meta_path = meta_path or index_path.with_suffix(".meta.json")
        self._lock = threading.RLock()
        self._index: Any = None
        self._dimension: int | None = None
        self._next_id: int = 1
        self._id_to_meta: dict[int, dict[str, str]] = {}
        self._chunk_to_id: dict[str, int] = {}
        self._loaded: bool = False

    @property
    def index_path(self) -> Path:
        return self._index_path

    @property
    def meta_path(self) -> Path:
        return self._meta_path

    def _reset_empty(self) -> None:
        self._index = None
        self._dimension = None
        self._next_id = 1
        self._id_to_meta = {}
        self._chunk_to_id = {}
        self._loaded = True

    def _load_locked(self) -> None:
        if self._loaded:
            return

        has_index = self._index_path.is_file()
        has_meta = self._meta_path.is_file()
        if not has_index and not has_meta:
            self._reset_empty()
            return
        if has_index != has_meta:
            raise VectorStoreError(
                "FAISS index and metadata sidecar are inconsistent (one file is missing). "
                "Run knowledge-base rebuild."
            )

        faiss = _import_faiss()
        try:
            loaded_index = faiss.read_index(str(self._index_path))
            raw_meta = json.loads(self._meta_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise VectorStoreError(
                f"Failed to load persisted FAISS index: {type(exc).__name__}. "
                "Run knowledge-base rebuild."
            ) from exc

        id_map_raw = raw_meta.get("id_to_meta")
        if not isinstance(id_map_raw, dict):
            raise VectorStoreError("FAISS metadata mapping is corrupted.")

        id_to_meta: dict[int, dict[str, str]] = {}
        chunk_to_id: dict[str, int] = {}
        for k, v in id_map_raw.items():
            vid = int(k)
            cid = str(v["chunk_id"])
            did = str(v["document_id"])
            id_to_meta[vid] = {"chunk_id": cid, "document_id": did}
            chunk_to_id[cid] = vid

        if int(loaded_index.ntotal) != len(id_to_meta):
            raise VectorStoreError(
                "FAISS index vector count does not match metadata mapping. "
                "Run knowledge-base rebuild."
            )

        self._index = loaded_index
        self._dimension = int(raw_meta.get("dimension", loaded_index.d))
        self._next_id = max(int(raw_meta.get("next_id", 1)), max(id_to_meta.keys(), default=0) + 1)
        self._id_to_meta = id_to_meta
        self._chunk_to_id = chunk_to_id
        self._loaded = True

    def _persist_locked(self) -> None:
        self._index_path.parent.mkdir(parents=True, exist_ok=True)
        meta_payload = {
            "dimension": self._dimension,
            "next_id": self._next_id,
            "id_to_meta": {str(k): v for k, v in self._id_to_meta.items()},
        }
        if self._index is None:
            # Remove stale index if empty.
            if self._index_path.exists():
                self._index_path.unlink()
            _atomic_write_json(self._meta_path, meta_payload)
            return

        faiss = _import_faiss()
        tmp_index = self._index_path.with_suffix(self._index_path.suffix + ".tmp")
        faiss.write_index(self._index, str(tmp_index))
        os.replace(tmp_index, self._index_path)
        _atomic_write_json(self._meta_path, meta_payload)
        set_faiss_vector_count(int(self._index.ntotal) if self._index is not None else 0)

    def add_chunks(
        self,
        *,
        chunk_ids: list[str],
        document_id: str,
        embeddings: np.ndarray,
    ) -> dict[str, int]:
        """Add normalized chunk vectors, skipping any ``chunk_id`` already indexed."""
        if not chunk_ids:
            return {}
        arr = normalize_vectors(embeddings)
        if arr.shape[0] != len(chunk_ids):
            raise ValueError("embeddings row count must match chunk_ids length.")
        if arr.shape[1] == 0:
            raise ValueError("embedding vectors must have positive dimension.")

        faiss = _import_faiss()
        with self._lock:
            self._load_locked()

            # Filter out duplicates before allocating vector IDs.
            new_rows: list[int] = []
            assigned: dict[str, int] = {}
            for idx, cid in enumerate(chunk_ids):
                if cid in self._chunk_to_id:
                    assigned[cid] = self._chunk_to_id[cid]
                else:
                    new_rows.append(idx)

            if not new_rows:
                return assigned

            dim = int(arr.shape[1])
            if self._index is None:
                base_index = faiss.IndexFlatIP(dim)
                self._index = faiss.IndexIDMap2(base_index)
                self._dimension = dim
            elif self._dimension != dim:
                raise VectorStoreError(
                    f"Embedding dimension mismatch: index expects {self._dimension}, got {dim}."
                )

            selected = np.ascontiguousarray(arr[new_rows], dtype=np.float32)
            ids = np.arange(self._next_id, self._next_id + len(new_rows), dtype=np.int64)
            self._index.add_with_ids(selected, ids)

            for offset, row_idx in enumerate(new_rows):
                vid = int(ids[offset])
                cid = chunk_ids[row_idx]
                self._id_to_meta[vid] = {"chunk_id": cid, "document_id": document_id}
                self._chunk_to_id[cid] = vid
                assigned[cid] = vid

            self._next_id += len(new_rows)
            self._persist_locked()
            return assigned

    def remove_document(self, document_id: str) -> int:
        """Remove all vectors belonging to ``document_id`` and persist atomically."""
        faiss = _import_faiss()
        with self._lock:
            self._load_locked()
            to_remove = [
                vid
                for vid, meta in self._id_to_meta.items()
                if meta.get("document_id") == document_id
            ]
            if not to_remove or self._index is None:
                return 0

            selector = faiss.IDSelectorArray(np.array(to_remove, dtype=np.int64))
            self._index.remove_ids(selector)
            for vid in to_remove:
                meta = self._id_to_meta.pop(vid, None)
                if meta is not None:
                    self._chunk_to_id.pop(meta["chunk_id"], None)

            if not self._id_to_meta:
                self._index = None
                self._dimension = None
            self._persist_locked()
            return len(to_remove)

    def clear_and_rebuild(
        self,
        entries: list[tuple[str, str]],
        embeddings: np.ndarray | None,
    ) -> dict[str, int]:
        """Atomically replace the entire index with ``(chunk_id, document_id)`` entries."""
        faiss = _import_faiss()
        with self._lock:
            self._index = None
            self._dimension = None
            self._next_id = 1
            self._id_to_meta = {}
            self._chunk_to_id = {}
            self._loaded = True

            if not entries or embeddings is None or len(entries) == 0:
                self._persist_locked()
                return {}

            arr = normalize_vectors(embeddings)
            if arr.shape[0] != len(entries):
                raise ValueError("embeddings row count must match entries length.")

            dim = int(arr.shape[1])
            base_index = faiss.IndexFlatIP(dim)
            self._index = faiss.IndexIDMap2(base_index)
            self._dimension = dim

            ids = np.arange(1, len(entries) + 1, dtype=np.int64)
            self._index.add_with_ids(np.ascontiguousarray(arr, dtype=np.float32), ids)

            assigned: dict[str, int] = {}
            for offset, (cid, did) in enumerate(entries):
                vid = int(ids[offset])
                self._id_to_meta[vid] = {"chunk_id": cid, "document_id": did}
                self._chunk_to_id[cid] = vid
                assigned[cid] = vid

            self._next_id = len(entries) + 1
            self._persist_locked()
            return assigned

    def search(
        self,
        query_embedding: np.ndarray,
        *,
        top_k: int = 5,
        min_score: float = 0.0,
        allowed_document_ids: set[str] | None = None,
    ) -> list[VectorSearchHit]:
        """Search for top-k cosine-similar chunks respecting document access filter."""
        with self._lock:
            self._load_locked()
            if self._index is None or not self._id_to_meta:
                return []

            q = normalize_vectors(query_embedding)
            if q.shape[0] != 1 or q.shape[1] != self._dimension:
                raise VectorStoreError(
                    f"Query dimension mismatch: expected {self._dimension}, got {q.shape[1]}."
                )

            # Over-fetch when filtering by allowed_document_ids so access filters don't starve hits.
            ntotal = int(self._index.ntotal)
            search_k = ntotal if allowed_document_ids is not None else min(ntotal, max(1, top_k))
            scores, ids = self._index.search(np.ascontiguousarray(q, dtype=np.float32), search_k)

            hits: list[VectorSearchHit] = []
            for score, vid in zip(scores[0].tolist(), ids[0].tolist(), strict=False):
                if vid < 0:
                    continue
                if score < min_score:
                    continue
                meta = self._id_to_meta.get(int(vid))
                if meta is None:
                    continue
                if (
                    allowed_document_ids is not None
                    and meta["document_id"] not in allowed_document_ids
                ):
                    continue
                hits.append(
                    VectorSearchHit(
                        vector_id=int(vid),
                        chunk_id=meta["chunk_id"],
                        document_id=meta["document_id"],
                        score=round(float(score), 4),
                    )
                )
                if len(hits) >= top_k:
                    break
            return hits

    def status(self) -> dict[str, Any]:
        """Inspect index persistence, vector count, and consistency without mutating disk."""
        try:
            import faiss  # noqa: F401

            faiss_installed = True
        except ImportError:
            faiss_installed = False

        if not faiss_installed:
            return {
                "faiss_installed": False,
                "index_exists": self._index_path.is_file(),
                "meta_exists": self._meta_path.is_file(),
                "consistent": False,
                "vector_count": 0,
                "dimension": None,
                "error": "The 'faiss-cpu' package is not installed.",
            }

        with self._lock:
            try:
                self._loaded = False
                self._load_locked()
                count = int(self._index.ntotal) if self._index is not None else 0
                set_faiss_vector_count(count)
                return {
                    "faiss_installed": True,
                    "index_exists": self._index_path.is_file(),
                    "meta_exists": self._meta_path.is_file(),
                    "consistent": True,
                    "vector_count": count,
                    "dimension": self._dimension,
                    "error": None,
                }
            except VectorStoreError as exc:
                return {
                    "faiss_installed": True,
                    "index_exists": self._index_path.is_file(),
                    "meta_exists": self._meta_path.is_file(),
                    "consistent": False,
                    "vector_count": 0,
                    "dimension": None,
                    "error": str(exc),
                }


def cosine_search_stored_vectors(
    chunk_docs: list[dict[str, Any]],
    query_embedding: np.ndarray,
    *,
    top_k: int = 5,
    min_score: float = 0.0,
) -> list[VectorSearchHit]:
    """Exact L2-normalized cosine similarity search over MongoDB-persisted float32 vectors.

    Produces the same inner-product scores as ``faiss.IndexFlatIP`` without requiring
    the ``faiss-cpu`` wheel or local persistent disk (survives Render Free idle sleeps).
    """
    if not chunk_docs or top_k <= 0:
        return []
    q = normalize_vectors(query_embedding)
    if q.shape[0] != 1 or q.shape[1] == 0:
        raise VectorStoreError("Query embedding must be a non-empty 1D/2D vector.")
    q_dim = int(q.shape[1])

    vectors: list[np.ndarray] = []
    meta_rows: list[tuple[int, str, str]] = []
    for doc in chunk_docs:
        vec = decode_embedding_b64(doc.get("embedding_b64"), expected_dim=q_dim)
        if vec is None:
            continue
        vectors.append(vec)
        raw_vid = doc.get("vector_id")
        meta_rows.append(
            (
                int(raw_vid) if isinstance(raw_vid, int) else len(meta_rows) + 1,
                str(doc["chunk_id"]),
                str(doc["document_id"]),
            )
        )

    if not vectors:
        return []

    matrix = normalize_vectors(np.vstack(vectors))
    scores = (matrix @ q[0]).tolist()
    ranked = sorted(
        zip(scores, meta_rows, strict=True),
        key=lambda item: item[0],
        reverse=True,
    )
    hits: list[VectorSearchHit] = []
    for score, (vid, cid, did) in ranked:
        if score < min_score:
            continue
        hits.append(
            VectorSearchHit(
                vector_id=vid,
                chunk_id=cid,
                document_id=did,
                score=round(float(score), 4),
            )
        )
        if len(hits) >= top_k:
            break
    return hits
