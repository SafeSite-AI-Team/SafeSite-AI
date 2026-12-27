"""Safety document upload, extraction, chunking, FAISS indexing, and RBAC retrieval service."""

from __future__ import annotations

import asyncio
import gc
import hashlib
import importlib.util
import logging
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import UploadFile
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.core.dependencies import is_admin
from app.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.metrics import (
    record_rag_embedding,
    record_rag_retrieval,
    set_stored_vector_count,
)
from app.models.common import (
    DOCUMENT_CHUNKS_COLLECTION,
    DOCUMENTS_COLLECTION,
    serialize_id,
)
from app.models.enums import DocumentAccessScope, DocumentStatus
from app.rag.chunker import chunk_segments
from app.rag.document_loader import DocumentExtractionError, extract_document_text
from app.rag.embeddings import (
    EmbeddingProvider,
    EmbeddingUnavailableError,
    WorkerEmbeddingProvider,
    encode_embedding_b64,
    get_fastembed_singleton,
    inspect_embedding_status,
)
from app.rag.keyword_search import rank_chunks_bm25
from app.rag.vector_store import (
    FAISSVectorStore,
    VectorStoreError,
    cosine_search_stored_vectors,
)
from app.schemas.ai import SourceReference
from app.schemas.common import PaginatedResponse
from app.schemas.document import (
    DocumentResponse,
    KnowledgeBaseRebuildResponse,
    KnowledgeBaseStatusResponse,
)
from app.services.pagination import build_paginated_response
from app.services.video_service import sanitize_display_filename
from app.utils import utc_now
from app.workers.manager import worker_manager

logger = logging.getLogger(__name__)

_UPLOAD_CHUNK_SIZE = 1024 * 1024
_EMBED_BATCH_SIZE = 8
_LOW_RAM_EMBED_BATCH_SIZE = 2
_REBUILD_MAX_CHUNKS_PER_CALL = 16
_REBUILD_SLICE_SECONDS = 25.0
_MAX_LEXICAL_FALLBACK_CHUNKS = 2000
_MAX_MONGODB_VECTOR_CHUNKS = 5000
_ALLOWED_DOCUMENT_MIMES = frozenset(
    {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "text/plain",
        "application/octet-stream",
    }
)


def sync_stored_vector_count_metric(db: Database[Any]) -> int | None:
    """Refresh ``safesite_rag_stored_vectors`` from MongoDB fail-safely."""
    try:
        count = int(
            db[DOCUMENT_CHUNKS_COLLECTION].count_documents({"embedding_dim": {"$gt": 0}})
        )
    except PyMongoError as exc:
        logger.debug("Could not refresh stored vector count metric: %s", type(exc).__name__)
        return None
    set_stored_vector_count(count)
    return count


def _available_embedding_backend(embedder: EmbeddingProvider | None = None) -> str | None:
    """Detect active embedding runtime without importing Torch or spawning a worker."""
    if embedder is not None:
        return "injected"
    if importlib.util.find_spec("sentence_transformers") is not None:
        return "sentence_transformers"
    if importlib.util.find_spec("fastembed") is not None:
        return "fastembed_onnx"
    return None


def _is_faiss_available(vector_store: FAISSVectorStore | None = None) -> bool:
    """Return True when an injected vector store or ``faiss-cpu`` package is usable."""
    if vector_store is not None:
        return True
    return importlib.util.find_spec("faiss") is not None


def _missing_rag_runtime_message(
    *,
    need_embedder: bool = True,
    need_faiss: bool = True,
) -> str | None:
    """Report missing optional RAG packages without importing Torch or spawning a worker."""
    missing: list[str] = []
    if need_embedder and _available_embedding_backend() is None:
        missing.append("sentence-transformers/fastembed")
    if need_faiss and not _is_faiss_available():
        missing.append("faiss-cpu")
    if not missing:
        return None
    pkgs = ", ".join(missing)
    return (
        f"Vector indexing unavailable because {pkgs} "
        f"{'is' if len(missing) == 1 else 'are'} not installed in this deployment runtime."
    )


def _embed_in_batches(
    active_embedder: EmbeddingProvider,
    texts: list[str],
    *,
    batch_size: int = _EMBED_BATCH_SIZE,
) -> np.ndarray:
    """Embed texts in bounded small batches and record latency metrics fail-safely."""
    if not texts:
        return np.empty((0, 0), dtype=np.float32)
    step = max(1, int(batch_size))
    batches: list[np.ndarray] = []
    for start in range(0, len(texts), step):
        batch = texts[start : start + step]
        t0 = time.perf_counter()
        vecs = active_embedder.embed_texts(batch)
        record_rag_embedding(time.perf_counter() - t0)
        batches.append(np.asarray(vecs, dtype=np.float32))
    return np.vstack(batches)


def build_vector_store(settings: Settings) -> FAISSVectorStore:
    """Create a ``FAISSVectorStore`` pointing to configured storage paths."""
    return FAISSVectorStore(
        index_path=settings.faiss_index_path,
        meta_path=settings.faiss_meta_path,
    )


def build_embedder(settings: Settings) -> EmbeddingProvider:
    """Select isolated PyTorch worker when installed, else lightweight FastEmbed ONNX."""
    if importlib.util.find_spec("sentence_transformers") is not None:
        return WorkerEmbeddingProvider(worker_manager.get_embedding_client(settings))
    return get_fastembed_singleton(settings)


def resolve_safe_document_path(documents_dir: Path, stored_filename: str) -> Path:
    """Resolve a stored document filename strictly inside ``documents_dir``."""
    base = documents_dir.resolve()
    target = (base / stored_filename).resolve()
    if base not in target.parents and target != base:
        raise BadRequestError(message="Invalid stored document path.")
    return target


def validate_document_upload(
    *,
    filename: str | None,
    content_type: str | None,
    settings: Settings,
) -> tuple[str, str, str]:
    """Validate document extension and content type, returning ``(safe_name, ext, mime)``."""
    safe_name = sanitize_display_filename(filename)
    ext = Path(safe_name).suffix.lower()
    allowed_exts = {item.lower() for item in settings.document_allowed_extensions}
    if not ext or ext not in allowed_exts:
        raise BadRequestError(
            message=f"Unsupported document file extension '{ext or 'none'}'.",
            detail={"allowed_extensions": sorted(allowed_exts)},
        )

    mime = (content_type or "").split(";")[0].strip().lower()
    if mime and mime not in _ALLOWED_DOCUMENT_MIMES:
        raise BadRequestError(
            message=f"Unsupported document content type '{mime}'.",
            detail={"allowed_content_types": sorted(_ALLOWED_DOCUMENT_MIMES)},
        )
    return safe_name, ext, mime or "application/octet-stream"


def serialize_document(doc: dict[str, Any]) -> DocumentResponse:
    """Convert a MongoDB document record into ``DocumentResponse`` (no server paths)."""
    return DocumentResponse(
        id=serialize_id(doc["_id"]),
        document_id=doc["document_id"],
        title=doc["title"],
        description=doc.get("description"),
        original_filename=doc["original_filename"],
        content_type=doc["content_type"],
        file_extension=doc["file_extension"],
        size_bytes=int(doc["size_bytes"]),
        sha256=doc["sha256"],
        access_scope=DocumentAccessScope(
            doc.get("access_scope", DocumentAccessScope.ALL_AUTHENTICATED.value)
        ),
        status=DocumentStatus(doc.get("status", DocumentStatus.UPLOADED.value)),
        page_count=doc.get("page_count"),
        char_count=int(doc.get("char_count", 0)),
        chunk_count=int(doc.get("chunk_count", 0)),
        indexed_chunk_count=int(doc.get("indexed_chunk_count", 0)),
        truncated=bool(doc.get("truncated", False)),
        warnings=list(doc.get("warnings") or []),
        error_message=doc.get("error_message"),
        uploaded_by=doc["uploaded_by"],
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
        indexed_at=doc.get("indexed_at"),
    )


def _get_document_doc(db: Database[Any], document_id: str) -> dict[str, Any]:
    try:
        doc = db[DOCUMENTS_COLLECTION].find_one({"document_id": document_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching document.") from exc
    if doc is None:
        raise NotFoundError(message=f"Document '{document_id}' not found.")
    return doc


def _ensure_document_access(doc: dict[str, Any], current_user: dict[str, Any]) -> None:
    if is_admin(current_user):
        return
    scope = doc.get("access_scope", DocumentAccessScope.ALL_AUTHENTICATED.value)
    if scope != DocumentAccessScope.ALL_AUTHENTICATED.value:
        raise ForbiddenError(message="You do not have permission to access this document.")


def _allowed_document_ids_for_user(db: Database[Any], current_user: dict[str, Any]) -> set[str]:
    query: dict[str, Any] = {"status": DocumentStatus.INDEXED.value}
    if not is_admin(current_user):
        query["access_scope"] = DocumentAccessScope.ALL_AUTHENTICATED.value
    try:
        docs = db[DOCUMENTS_COLLECTION].find(query, {"document_id": 1})
        return {str(d["document_id"]) for d in docs}
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while resolving authorized documents."
        ) from exc


def _allowed_document_ids_for_lexical_fallback(
    db: Database[Any],
    current_user: dict[str, Any],
) -> set[str]:
    query: dict[str, Any] = {
        "status": {
            "$in": [
                DocumentStatus.INDEXED.value,
                DocumentStatus.EXTRACTED_ONLY.value,
            ]
        }
    }
    if not is_admin(current_user):
        query["access_scope"] = DocumentAccessScope.ALL_AUTHENTICATED.value
    try:
        docs = db[DOCUMENTS_COLLECTION].find(query, {"document_id": 1})
        return {str(d["document_id"]) for d in docs}
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while resolving authorized documents."
        ) from exc


async def upload_and_ingest_document(
    db: Database[Any],
    *,
    file: UploadFile,
    title: str | None,
    description: str | None,
    access_scope: DocumentAccessScope,
    current_user: dict[str, Any],
    settings: Settings,
    embedder: EmbeddingProvider | None = None,
    vector_store: FAISSVectorStore | None = None,
) -> DocumentResponse:
    """Validate, save, extract, chunk, and index a safety document."""
    safe_name, ext, mime = validate_document_upload(
        filename=file.filename,
        content_type=file.content_type,
        settings=settings,
    )
    doc_title = (title.strip() if title and title.strip() else Path(safe_name).stem)[:160]

    settings.ensure_storage_dirs()
    document_id = f"doc_{uuid.uuid4().hex}"
    stored_filename = f"{document_id}{ext}"
    target_path = resolve_safe_document_path(settings.documents_dir, stored_filename)

    hasher = hashlib.sha256()
    total_bytes = 0
    max_bytes = settings.document_max_upload_bytes

    try:
        with target_path.open("wb") as handle:
            while True:
                chunk = await file.read(_UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise BadRequestError(
                        message=(
                            "Document exceeds maximum upload size of "
                            f"{settings.document_max_upload_mb} MB."
                        )
                    )
                hasher.update(chunk)
                handle.write(chunk)

        if total_bytes == 0:
            raise BadRequestError(message="Uploaded document file is empty.")

        extraction = extract_document_text(
            target_path,
            extension=ext,
            max_chars=settings.document_max_extracted_chars,
        )
    except (BadRequestError, DocumentExtractionError) as exc:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        if isinstance(exc, DocumentExtractionError):
            raise BadRequestError(message=str(exc)) from exc
        raise
    except Exception:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise

    now = utc_now()
    warnings: list[str] = []
    if extraction.truncated:
        warnings.append(
            f"Extracted text truncated at {settings.document_max_extracted_chars} characters."
        )

    status = DocumentStatus.EXTRACTED_ONLY
    chunk_count = 0
    indexed_chunk_count = 0
    indexed_at = None
    error_message: str | None = None
    chunks = []

    if extraction.ocr_required:
        status = DocumentStatus.OCR_REQUIRED
        warnings.append(
            "PDF contains no extractable text (likely scanned/image-only). OCR is required."
        )
    else:
        chunks = chunk_segments(
            extraction.segments,
            document_id=document_id,
            document_title=doc_title,
            chunk_size=settings.rag_chunk_size,
            chunk_overlap=settings.rag_chunk_overlap,
        )
        chunk_count = len(chunks)

    document_record: dict[str, Any] = {
        "document_id": document_id,
        "title": doc_title,
        "description": description.strip() if description else None,
        "original_filename": safe_name,
        "stored_filename": stored_filename,
        "content_type": mime,
        "file_extension": ext,
        "size_bytes": total_bytes,
        "sha256": hasher.hexdigest(),
        "access_scope": access_scope.value,
        "status": status.value,
        "page_count": extraction.page_count,
        "char_count": extraction.char_count,
        "chunk_count": chunk_count,
        "indexed_chunk_count": 0,
        "truncated": extraction.truncated,
        "warnings": warnings,
        "error_message": None,
        "uploaded_by": serialize_id(current_user["_id"]),
        "created_at": now,
        "updated_at": now,
        "indexed_at": None,
    }

    try:
        res = db[DOCUMENTS_COLLECTION].insert_one(document_record)
        document_record["_id"] = res.inserted_id

        for chunk in chunks:
            db[DOCUMENT_CHUNKS_COLLECTION].insert_one(
                {
                    "chunk_id": chunk.chunk_id,
                    "document_id": document_id,
                    "document_title": chunk.document_title,
                    "chunk_index": chunk.chunk_index,
                    "page_number": chunk.page_number,
                    "text": chunk.text,
                    "char_count": chunk.char_count,
                    "vector_id": None,
                    "created_at": now,
                }
            )
    except PyMongoError as exc:
        target_path.unlink(missing_ok=True)
        raise ServiceUnavailableError(
            message="Database error while storing document metadata."
        ) from exc

    # Index embeddings into FAISS (when installed) and ALWAYS persist vectors in MongoDB
    # so semantic RAG survives ephemeral container restarts (e.g. Render Free sleeps).
    if chunks:
        embed_backend = _available_embedding_backend(embedder)
        use_faiss = _is_faiss_available(vector_store)
        missing_msg = (
            _missing_rag_runtime_message(need_embedder=True, need_faiss=False)
            if embed_backend is None
            else None
        )
        added_to_faiss = False
        active_store: FAISSVectorStore | None = None
        if missing_msg is not None:
            status = DocumentStatus.EXTRACTED_ONLY
            error_message = missing_msg
            warnings.append(f"Document text extracted but not vector-indexed: {missing_msg}")
            logger.warning(
                "Skipping vector indexing; no embedding backend available.",
                extra={"document_id": document_id, "reason": missing_msg},
            )
        else:
            active_embedder = embedder or build_embedder(settings)
            active_store = (vector_store or build_vector_store(settings)) if use_faiss else None
            try:
                batch_sz = (
                    _EMBED_BATCH_SIZE if active_store is not None else _LOW_RAM_EMBED_BATCH_SIZE
                )
                vectors = await asyncio.to_thread(
                    _embed_in_batches,
                    active_embedder,
                    [c.text for c in chunks],
                    batch_size=batch_sz,
                )
                if vectors.ndim != 2 or vectors.shape[0] != len(chunks) or vectors.shape[1] == 0:
                    raise ValueError("Embedding backend returned invalid vector shape.")
                dim = int(vectors.shape[1])

                if active_store is not None:
                    mapping = active_store.add_chunks(
                        chunk_ids=[c.chunk_id for c in chunks],
                        document_id=document_id,
                        embeddings=vectors,
                    )
                    added_to_faiss = True
                else:
                    # Deterministic monotonic integer IDs stored alongside embedding_b64 in MongoDB.
                    existing_max = 0
                    for d in db[DOCUMENT_CHUNKS_COLLECTION].find({}, {"vector_id": 1}):
                        v = d.get("vector_id")
                        if isinstance(v, int) and v > existing_max:
                            existing_max = v
                    mapping = {
                        c.chunk_id: existing_max + idx + 1 for idx, c in enumerate(chunks)
                    }

                for idx, chunk in enumerate(chunks):
                    vid = mapping.get(chunk.chunk_id)
                    db[DOCUMENT_CHUNKS_COLLECTION].update_one(
                        {"chunk_id": chunk.chunk_id},
                        {
                            "$set": {
                                "vector_id": vid,
                                "embedding_b64": encode_embedding_b64(vectors[idx]),
                                "embedding_dim": dim,
                                "embedding_model": active_embedder.model_name,
                            }
                        },
                    )
                indexed_chunk_count = len(mapping)
                status = DocumentStatus.INDEXED
                indexed_at = utc_now()
            except (EmbeddingUnavailableError, VectorStoreError, ValueError) as exc:
                status = DocumentStatus.EXTRACTED_ONLY
                error_message = str(exc)
                warnings.append(f"Document text extracted but not vector-indexed: {exc}")
                logger.warning(
                    "Document vector indexing failed; stored as EXTRACTED_ONLY.",
                    extra={"document_id": document_id, "error_type": type(exc).__name__},
                )
            except PyMongoError as exc:
                if added_to_faiss and active_store is not None:
                    try:
                        active_store.remove_document(document_id)
                    except VectorStoreError as rollback_exc:
                        logger.warning(
                            "Failed to roll back FAISS vectors after MongoDB error.",
                            extra={
                                "document_id": document_id,
                                "error_type": type(rollback_exc).__name__,
                            },
                        )
                logger.error(
                    "MongoDB error while recording vector ID mappings.",
                    extra={"document_id": document_id, "error_type": type(exc).__name__},
                )
                raise ServiceUnavailableError(
                    message="Database error while recording vector ID mappings."
                ) from exc

        update_fields = {
            "status": status.value,
            "indexed_chunk_count": indexed_chunk_count,
            "warnings": warnings,
            "error_message": error_message,
            "indexed_at": indexed_at,
            "updated_at": utc_now(),
        }
        try:
            db[DOCUMENTS_COLLECTION].update_one(
                {"_id": document_record["_id"]},
                {"$set": update_fields},
            )
            document_record.update(update_fields)
            if indexed_chunk_count > 0:
                sync_stored_vector_count_metric(db)
        except PyMongoError as exc:
            raise ServiceUnavailableError(
                message="Database error while finalizing document status."
            ) from exc

    logger.info(
        "Processed safety document upload.",
        extra={
            "document_id": document_id,
            "status": status.value,
            "chunk_count": chunk_count,
            "indexed_chunk_count": indexed_chunk_count,
        },
    )
    return serialize_document(document_record)


def list_documents(
    db: Database[Any],
    *,
    current_user: dict[str, Any],
    page: int = 1,
    page_size: int = 20,
    status_filter: DocumentStatus | None = None,
) -> PaginatedResponse[DocumentResponse]:
    """List documents visible to the authenticated user."""
    query: dict[str, Any] = {}
    if not is_admin(current_user):
        query["access_scope"] = DocumentAccessScope.ALL_AUTHENTICATED.value
    if status_filter is not None:
        query["status"] = status_filter.value

    skip = (page - 1) * page_size
    try:
        col = db[DOCUMENTS_COLLECTION]
        total = col.count_documents(query)
        cursor = col.find(query).sort("created_at", DESCENDING).skip(skip).limit(page_size)
        items = [serialize_document(doc) for doc in cursor]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing documents.") from exc

    return build_paginated_response(items=items, total=total, page=page, page_size=page_size)


def get_document(
    db: Database[Any],
    document_id: str,
    current_user: dict[str, Any],
) -> DocumentResponse:
    """Return metadata for a single safety document after checking access scope."""
    doc = _get_document_doc(db, document_id)
    _ensure_document_access(doc, current_user)
    return serialize_document(doc)


def delete_document(
    db: Database[Any],
    *,
    document_id: str,
    settings: Settings,
    vector_store: FAISSVectorStore | None = None,
) -> str:
    """Delete a document, its MongoDB chunks, stored file, and FAISS index entries."""
    doc = _get_document_doc(db, document_id)
    active_store = vector_store or build_vector_store(settings)
    removed_vectors = 0
    try:
        removed_vectors = active_store.remove_document(document_id)
    except VectorStoreError as exc:
        logger.warning(
            "Could not remove document vectors from FAISS during deletion.",
            extra={"document_id": document_id, "error": str(exc)},
        )

    try:
        chunks_cursor = db[DOCUMENT_CHUNKS_COLLECTION].find(
            {"document_id": document_id},
            {"_id": 1},
        )
        chunk_count = 0
        for chunk_doc in list(chunks_cursor):
            db[DOCUMENT_CHUNKS_COLLECTION].delete_one({"_id": chunk_doc["_id"]})
            chunk_count += 1
        db[DOCUMENTS_COLLECTION].delete_one({"_id": doc["_id"]})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while deleting document.") from exc

    sync_stored_vector_count_metric(db)

    stored_name = doc.get("stored_filename")
    if stored_name:
        try:
            file_path = resolve_safe_document_path(settings.documents_dir, stored_name)
            file_path.unlink(missing_ok=True)
        except BadRequestError:
            pass

    logger.info(
        "Deleted safety document.",
        extra={
            "document_id": document_id,
            "chunks_deleted": chunk_count,
            "vectors_removed": removed_vectors,
        },
    )
    return (
        f"Document '{document_id}' deleted "
        f"({chunk_count} chunk(s), {removed_vectors} vector(s) removed)."
    )


def _retrieve_via_lexical_fallback(
    db: Database[Any],
    *,
    query_text: str,
    current_user: dict[str, Any],
    top_k: int,
    started: float,
    reason_message: str,
) -> tuple[list[SourceReference], str, str | None]:
    """Match authorized MongoDB chunks with BM25 when FAISS/embeddings are unavailable."""
    allowed_doc_ids = _allowed_document_ids_for_lexical_fallback(db, current_user)
    if not allowed_doc_ids:
        record_rag_retrieval(
            status="no_indexed_documents",
            duration_seconds=time.perf_counter() - started,
            source_count=0,
        )
        return (
            [],
            "no_indexed_documents",
            "No uploaded safety documents are available for your account.",
        )

    try:
        chunk_docs = list(
            db[DOCUMENT_CHUNKS_COLLECTION]
            .find(
                {"document_id": {"$in": list(allowed_doc_ids)}},
                {
                    "document_id": 1,
                    "document_title": 1,
                    "chunk_id": 1,
                    "chunk_index": 1,
                    "page_number": 1,
                    "text": 1,
                },
            )
            .limit(_MAX_LEXICAL_FALLBACK_CHUNKS)
        )
    except PyMongoError as exc:
        record_rag_retrieval(
            status="error",
            duration_seconds=time.perf_counter() - started,
            source_count=0,
        )
        raise ServiceUnavailableError(
            message="Database error while searching safety document chunks."
        ) from exc

    sources = rank_chunks_bm25(chunk_docs, query_text=query_text, top_k=top_k)
    if not sources:
        record_rag_retrieval(
            status="no_matches",
            duration_seconds=time.perf_counter() - started,
            source_count=0,
        )
        return (
            [],
            "no_matches",
            "No uploaded safety document excerpts matched via lexical search "
            "(semantic FAISS embeddings are unavailable on this host).",
        )

    record_rag_retrieval(
        status="keyword_fallback",
        duration_seconds=time.perf_counter() - started,
        source_count=len(sources),
        top_score=max(s.score for s in sources),
    )
    logger.warning(
        "RAG retrieval used MongoDB lexical fallback (FAISS/embeddings unavailable).",
        extra={"source_count": len(sources), "reason": reason_message},
    )
    return (
        sources,
        "keyword_fallback",
        "Semantic FAISS embeddings are unavailable on this host; "
        "excerpts were matched using MongoDB lexical search.",
    )


def retrieve_relevant_chunks(
    db: Database[Any],
    *,
    query_text: str,
    current_user: dict[str, Any],
    settings: Settings,
    top_k: int | None = None,
    min_score: float | None = None,
    embedder: EmbeddingProvider | None = None,
    vector_store: FAISSVectorStore | None = None,
) -> tuple[list[SourceReference], str, str | None]:
    """Retrieve authorized semantic chunks from FAISS, or BM25 fallback when unavailable.

    Returns ``(sources, retrieval_status, warning)`` truthfully without fabricating hits.
    """
    started = time.perf_counter()
    k = top_k if top_k is not None else settings.rag_top_k
    embed_backend = _available_embedding_backend(embedder)
    use_faiss = _is_faiss_available(vector_store)

    if embed_backend is None:
        reason = _missing_rag_runtime_message(need_embedder=True, need_faiss=False) or ""
        return _retrieve_via_lexical_fallback(
            db,
            query_text=query_text,
            current_user=current_user,
            top_k=k,
            started=started,
            reason_message=reason,
        )

    allowed_doc_ids = _allowed_document_ids_for_user(db, current_user)
    if not allowed_doc_ids:
        # No INDEXED docs yet (e.g. EXTRACTED_ONLY PDF uploaded before rebuild); search lexically.
        return _retrieve_via_lexical_fallback(
            db,
            query_text=query_text,
            current_user=current_user,
            top_k=k,
            started=started,
            reason_message="No vector-indexed documents available yet.",
        )

    active_embedder = embedder or build_embedder(settings)
    threshold = min_score if min_score is not None else settings.rag_min_score

    if not use_faiss:
        try:
            chunk_docs = list(
                db[DOCUMENT_CHUNKS_COLLECTION]
                .find(
                    {"document_id": {"$in": list(allowed_doc_ids)}},
                    {
                        "document_id": 1,
                        "document_title": 1,
                        "chunk_id": 1,
                        "chunk_index": 1,
                        "page_number": 1,
                        "text": 1,
                        "vector_id": 1,
                        "embedding_b64": 1,
                    },
                )
                .limit(_MAX_MONGODB_VECTOR_CHUNKS)
            )
            query_vec = active_embedder.embed_texts([query_text])
            hits = cosine_search_stored_vectors(
                chunk_docs,
                query_vec,
                top_k=k,
                min_score=threshold,
            )
        except (EmbeddingUnavailableError, VectorStoreError, ValueError) as exc:
            logger.warning(
                "MongoDB semantic search failed; falling back to lexical search.",
                extra={"error_type": type(exc).__name__},
            )
            return _retrieve_via_lexical_fallback(
                db,
                query_text=query_text,
                current_user=current_user,
                top_k=k,
                started=started,
                reason_message=str(exc),
            )
        except PyMongoError as exc:
            record_rag_retrieval(
                status="error",
                duration_seconds=time.perf_counter() - started,
                source_count=0,
            )
            raise ServiceUnavailableError(
                message="Database error while loading stored document vectors."
            ) from exc

        if not hits:
            record_rag_retrieval(
                status="no_matches",
                duration_seconds=time.perf_counter() - started,
                source_count=0,
            )
            return (
                [],
                "no_matches",
                "No uploaded safety document excerpts met the semantic relevance threshold.",
            )

        by_chunk_id = {str(d["chunk_id"]): d for d in chunk_docs}
        sources = [
            SourceReference(
                document_id=hit.document_id,
                document_title=str(by_chunk_id[hit.chunk_id].get("document_title", "Untitled")),
                chunk_id=hit.chunk_id,
                chunk_index=int(by_chunk_id[hit.chunk_id].get("chunk_index", 0)),
                page_number=by_chunk_id[hit.chunk_id].get("page_number"),
                score=hit.score,
                snippet=str(by_chunk_id[hit.chunk_id].get("text", ""))[:600],
            )
            for hit in hits
            if hit.chunk_id in by_chunk_id
        ]
        record_rag_retrieval(
            status="semantic_mongodb",
            duration_seconds=time.perf_counter() - started,
            source_count=len(sources),
            top_score=max(s.score for s in sources),
        )
        return (
            sources,
            "semantic_mongodb",
            None,
        )

    active_store = vector_store or build_vector_store(settings)

    try:
        query_vec = active_embedder.embed_texts([query_text])
        hits = active_store.search(
            query_vec,
            top_k=k,
            min_score=threshold,
            allowed_document_ids=allowed_doc_ids,
        )
    except (EmbeddingUnavailableError, VectorStoreError) as exc:
        record_rag_retrieval(
            status="unavailable",
            duration_seconds=time.perf_counter() - started,
            source_count=0,
        )
        logger.warning(
            "RAG retrieval failed; falling back without citations.",
            extra={"error_type": type(exc).__name__},
        )
        return [], "unavailable", str(exc)

    if not hits:
        record_rag_retrieval(
            status="no_matches",
            duration_seconds=time.perf_counter() - started,
            source_count=0,
        )
        return (
            [],
            "no_matches",
            "No uploaded safety document excerpts met the relevance threshold.",
        )

    chunk_ids = [h.chunk_id for h in hits]
    try:
        chunk_docs = list(db[DOCUMENT_CHUNKS_COLLECTION].find({"chunk_id": {"$in": chunk_ids}}))
    except PyMongoError as exc:
        record_rag_retrieval(
            status="error",
            duration_seconds=time.perf_counter() - started,
            source_count=0,
        )
        raise ServiceUnavailableError(
            message="Database error while loading retrieved document chunks."
        ) from exc

    by_chunk_id = {d["chunk_id"]: d for d in chunk_docs}
    sources: list[SourceReference] = []
    for hit in hits:
        chunk = by_chunk_id.get(hit.chunk_id)
        if chunk is None:
            continue
        snippet = str(chunk.get("text", ""))[:600]
        sources.append(
            SourceReference(
                document_id=hit.document_id,
                document_title=str(chunk.get("document_title", "Untitled")),
                chunk_id=hit.chunk_id,
                chunk_index=int(chunk.get("chunk_index", 0)),
                page_number=chunk.get("page_number"),
                score=hit.score,
                snippet=snippet,
            )
        )

    if not sources:
        record_rag_retrieval(
            status="no_matches",
            duration_seconds=time.perf_counter() - started,
            source_count=0,
        )
        return [], "no_matches", "Retrieved vector references were missing in MongoDB."
    record_rag_retrieval(
        status="ok",
        duration_seconds=time.perf_counter() - started,
        source_count=len(sources),
        top_score=max(s.score for s in sources),
    )
    return sources, "ok", None


def get_knowledge_base_status(
    db: Database[Any],
    *,
    settings: Settings,
    vector_store: FAISSVectorStore | None = None,
) -> KnowledgeBaseStatusResponse:
    """Inspect FAISS / MongoDB vector store, embedding runtime, and DB alignment."""
    active_store = vector_store or build_vector_store(settings)
    faiss_info = active_store.status()
    emb_info = inspect_embedding_status(
        settings,
        worker_status=worker_manager.peek_embedding_status(settings),
    )

    try:
        docs_col = db[DOCUMENTS_COLLECTION]
        chunks_col = db[DOCUMENT_CHUNKS_COLLECTION]
        docs_total = docs_col.count_documents({})
        docs_indexed = docs_col.count_documents({"status": DocumentStatus.INDEXED.value})
        docs_extracted = docs_col.count_documents({"status": DocumentStatus.EXTRACTED_ONLY.value})
        docs_ocr = docs_col.count_documents({"status": DocumentStatus.OCR_REQUIRED.value})
        chunks_total = chunks_col.count_documents({})
        chunk_rows = list(chunks_col.find({}, {"vector_id": 1, "embedding_dim": 1}))
        chunks_indexed = sum(1 for d in chunk_rows if d.get("vector_id") is not None)
        stored_dims = [
            int(d["embedding_dim"])
            for d in chunk_rows
            if isinstance(d.get("embedding_dim"), int) and d["embedding_dim"] > 0
        ]
        stored_vector_count = len(stored_dims)
        stored_dim = stored_dims[0] if stored_dims else None
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while checking knowledge base status."
        ) from exc

    set_stored_vector_count(stored_vector_count)

    if faiss_info.get("faiss_installed"):
        faiss_info["vector_backend"] = "faiss"
        consistent_with_db = bool(
            faiss_info.get("consistent")
            and int(faiss_info.get("vector_count", 0)) == chunks_indexed
        )
    elif emb_info.get("embedding_backend") == "fastembed_onnx" or stored_vector_count > 0:
        # Truthfully report MongoDB-persisted float32 vectors (exact cosine similarity).
        vector_consistent = (
            stored_vector_count == chunks_indexed and stored_vector_count == chunks_total
        )
        faiss_info = {
            **faiss_info,
            "vector_backend": "mongodb_numpy",
            "vector_count": stored_vector_count,
            "dimension": stored_dim,
            "consistent": vector_consistent,
            "error": (
                "faiss-cpu is not installed; using MongoDB-persisted float32 vectors "
                "(exact cosine similarity)."
            ),
        }
        consistent_with_db = vector_consistent
    else:
        faiss_info["vector_backend"] = "none"
        consistent_with_db = False

    return KnowledgeBaseStatusResponse(
        faiss=faiss_info,
        embeddings=emb_info,
        documents_total=docs_total,
        documents_indexed=docs_indexed,
        documents_extracted_only=docs_extracted,
        documents_ocr_required=docs_ocr,
        chunks_in_db=chunks_total,
        chunks_indexed_in_db=chunks_indexed,
        consistent_with_db=consistent_with_db,
    )


def _rebuild_mongodb_vectors_resumable(
    db: Database[Any],
    *,
    active_embedder: EmbeddingProvider,
    all_docs: list[dict[str, Any]],
    max_chunks_per_call: int = _REBUILD_MAX_CHUNKS_PER_CALL,
    time_budget_seconds: float = _REBUILD_SLICE_SECONDS,
) -> KnowledgeBaseRebuildResponse:
    """Incrementally embed unindexed MongoDB chunks in tiny micro-batches.

    Persists each micro-batch immediately and bounds work per HTTP request so
    low-memory hosts (Render Free 512 MB / 0.1 vCPU) never hit OOM kills or
    proxy 502 timeouts, while resuming cleanly across repeated calls.
    """
    target_model = active_embedder.model_name
    try:
        meta_rows = list(
            db[DOCUMENT_CHUNKS_COLLECTION]
            .find(
                {},
                {
                    "chunk_id": 1,
                    "document_id": 1,
                    "chunk_index": 1,
                    "vector_id": 1,
                    "embedding_dim": 1,
                    "embedding_model": 1,
                },
            )
            .sort("chunk_index", ASCENDING)
        )
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while loading chunk metadata for rebuild."
        ) from exc

    if not meta_rows:
        set_stored_vector_count(0)
        return KnowledgeBaseRebuildResponse(
            documents_processed=len(all_docs),
            chunks_reindexed=0,
            vector_count=0,
            embedding_model=target_model,
            status="empty",
        )

    existing_max_vid = 0
    pending: list[dict[str, Any]] = []
    indexed_by_doc: dict[str, int] = {}
    total_by_doc: dict[str, int] = {}
    total_indexed = 0

    for row in meta_rows:
        did = str(row["document_id"])
        total_by_doc[did] = total_by_doc.get(did, 0) + 1
        vid = row.get("vector_id")
        if isinstance(vid, int) and vid > existing_max_vid:
            existing_max_vid = vid
        has_valid_vec = (
            isinstance(vid, int)
            and isinstance(row.get("embedding_dim"), int)
            and row["embedding_dim"] > 0
            and row.get("embedding_model") == target_model
        )
        if has_valid_vec:
            indexed_by_doc[did] = indexed_by_doc.get(did, 0) + 1
            total_indexed += 1
        else:
            pending.append(row)

    next_vid = existing_max_vid + 1
    newly_indexed = 0
    started = time.perf_counter()

    try:
        for start in range(0, len(pending), _LOW_RAM_EMBED_BATCH_SIZE):
            if newly_indexed >= max_chunks_per_call:
                break
            if newly_indexed > 0 and (time.perf_counter() - started) >= time_budget_seconds:
                break
            batch_meta = pending[start : start + _LOW_RAM_EMBED_BATCH_SIZE]
            batch_cids = [str(m["chunk_id"]) for m in batch_meta]
            text_docs = list(
                db[DOCUMENT_CHUNKS_COLLECTION].find(
                    {"chunk_id": {"$in": batch_cids}},
                    {"chunk_id": 1, "document_id": 1, "text": 1},
                )
            )
            by_cid = {str(d["chunk_id"]): d for d in text_docs}
            ordered = [by_cid[cid] for cid in batch_cids if cid in by_cid]
            if not ordered:
                continue

            vectors = _embed_in_batches(
                active_embedder,
                [str(d.get("text", "")) for d in ordered],
                batch_size=_LOW_RAM_EMBED_BATCH_SIZE,
            )
            if vectors.ndim != 2 or vectors.shape[0] != len(ordered) or vectors.shape[1] == 0:
                raise ValueError("Embedding backend returned invalid vector shape.")
            dim = int(vectors.shape[1])

            for idx, doc_chunk in enumerate(ordered):
                cid = str(doc_chunk["chunk_id"])
                did = str(doc_chunk["document_id"])
                vid = next_vid
                next_vid += 1
                db[DOCUMENT_CHUNKS_COLLECTION].update_one(
                    {"chunk_id": cid},
                    {
                        "$set": {
                            "vector_id": vid,
                            "embedding_b64": encode_embedding_b64(vectors[idx]),
                            "embedding_dim": dim,
                            "embedding_model": target_model,
                        }
                    },
                )
                indexed_by_doc[did] = indexed_by_doc.get(did, 0) + 1
                total_indexed += 1
                newly_indexed += 1

            set_stored_vector_count(total_indexed)
            del vectors, text_docs, ordered
            gc.collect()
    except (EmbeddingUnavailableError, VectorStoreError, ValueError) as exc:
        logger.warning(
            "Incremental knowledge base rebuild paused on embedding error.",
            extra={"error_type": type(exc).__name__, "newly_indexed": newly_indexed},
        )
        raise ServiceUnavailableError(
            message="Knowledge base rebuild failed.",
            detail=str(exc),
        ) from exc
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while persisting incremental chunk vectors."
        ) from exc

    now = utc_now()
    try:
        for doc in all_docs:
            did = str(doc["document_id"])
            if doc.get("status") == DocumentStatus.OCR_REQUIRED.value:
                continue
            indexed_n = indexed_by_doc.get(did, 0)
            expected_n = total_by_doc.get(did, int(doc.get("chunk_count", 0) or 0))
            doc_complete = expected_n > 0 and indexed_n >= expected_n
            new_status = (
                DocumentStatus.INDEXED.value
                if doc_complete
                else DocumentStatus.EXTRACTED_ONLY.value
            )
            db[DOCUMENTS_COLLECTION].update_one(
                {"_id": doc["_id"]},
                {
                    "$set": {
                        "status": new_status,
                        "indexed_chunk_count": indexed_n,
                        "error_message": None,
                        "indexed_at": now if doc_complete else None,
                        "updated_at": now,
                    }
                },
            )
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while updating rebuilt document counts."
        ) from exc

    set_stored_vector_count(total_indexed)
    remaining = max(0, len(meta_rows) - total_indexed)
    result_status = "partial" if remaining > 0 else "rebuilt"
    logger.info(
        "Completed MongoDB vector rebuild slice.",
        extra={
            "vector_backend": "mongodb_numpy",
            "status": result_status,
            "newly_indexed": newly_indexed,
            "total_indexed": total_indexed,
            "remaining": remaining,
        },
    )
    return KnowledgeBaseRebuildResponse(
        documents_processed=len(all_docs),
        chunks_reindexed=newly_indexed,
        vector_count=total_indexed,
        embedding_model=target_model,
        status=result_status,
    )


def rebuild_knowledge_base(
    db: Database[Any],
    *,
    settings: Settings,
    embedder: EmbeddingProvider | None = None,
    vector_store: FAISSVectorStore | None = None,
) -> KnowledgeBaseRebuildResponse:
    """Re-embed all existing MongoDB ``document_chunks`` in-place without re-uploading."""
    embed_backend = _available_embedding_backend(embedder)
    use_faiss = _is_faiss_available(vector_store)
    if embed_backend is None:
        missing_msg = (
            _missing_rag_runtime_message(need_embedder=True, need_faiss=False)
            or "No embedding backend installed."
        )
        logger.warning(
            "Knowledge base rebuild rejected; no embedding backend available.",
            extra={"reason": missing_msg},
        )
        raise ServiceUnavailableError(
            message="Knowledge base rebuild failed.",
            detail=missing_msg,
        )

    active_embedder = embedder or build_embedder(settings)
    if not use_faiss:
        try:
            all_docs = list(db[DOCUMENTS_COLLECTION].find({}))
        except PyMongoError as exc:
            raise ServiceUnavailableError(
                message="Database error while loading documents for rebuild."
            ) from exc
        return _rebuild_mongodb_vectors_resumable(
            db,
            active_embedder=active_embedder,
            all_docs=all_docs,
        )

    active_store = vector_store or build_vector_store(settings)

    try:
        all_docs = list(db[DOCUMENTS_COLLECTION].find({}))
        all_chunks = list(db[DOCUMENT_CHUNKS_COLLECTION].find({}).sort("chunk_index", ASCENDING))
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while loading chunks for rebuild."
        ) from exc

    if not all_chunks:
        if active_store is not None:
            active_store.clear_and_rebuild([], None)
        set_stored_vector_count(0)
        return KnowledgeBaseRebuildResponse(
            documents_processed=len(all_docs),
            chunks_reindexed=0,
            vector_count=0,
            embedding_model=active_embedder.model_name,
            status="empty",
        )

    try:
        vectors = _embed_in_batches(active_embedder, [str(c["text"]) for c in all_chunks])
        if vectors.ndim != 2 or vectors.shape[0] != len(all_chunks) or vectors.shape[1] == 0:
            raise ValueError("Embedding backend returned invalid vector shape.")
        dim = int(vectors.shape[1])
        entries = [(str(c["chunk_id"]), str(c["document_id"])) for c in all_chunks]
        if active_store is not None:
            mapping = active_store.clear_and_rebuild(entries, vectors)
        else:
            mapping = {cid: idx + 1 for idx, (cid, _) in enumerate(entries)}
    except (EmbeddingUnavailableError, VectorStoreError, ValueError) as exc:
        logger.warning(
            "Knowledge base rebuild failed during embedding or index write.",
            extra={"error_type": type(exc).__name__},
        )
        raise ServiceUnavailableError(
            message="Knowledge base rebuild failed.",
            detail=str(exc),
        ) from exc

    counts_by_doc: dict[str, int] = {}
    now = utc_now()
    try:
        for idx, chunk in enumerate(all_chunks):
            cid = str(chunk["chunk_id"])
            did = str(chunk["document_id"])
            vid = mapping.get(cid)
            db[DOCUMENT_CHUNKS_COLLECTION].update_one(
                {"chunk_id": cid},
                {
                    "$set": {
                        "vector_id": vid,
                        "embedding_b64": encode_embedding_b64(vectors[idx]),
                        "embedding_dim": dim,
                        "embedding_model": active_embedder.model_name,
                    }
                },
            )
            if vid is not None:
                counts_by_doc[did] = counts_by_doc.get(did, 0) + 1

        for doc in all_docs:
            did = str(doc["document_id"])
            if doc.get("status") == DocumentStatus.OCR_REQUIRED.value:
                continue
            indexed_n = counts_by_doc.get(did, 0)
            new_status = (
                DocumentStatus.INDEXED.value
                if indexed_n > 0
                else DocumentStatus.EXTRACTED_ONLY.value
            )
            db[DOCUMENTS_COLLECTION].update_one(
                {"_id": doc["_id"]},
                {
                    "$set": {
                        "status": new_status,
                        "indexed_chunk_count": indexed_n,
                        "error_message": None,
                        "indexed_at": now if indexed_n > 0 else None,
                        "updated_at": now,
                    }
                },
            )
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while updating rebuilt vector mappings."
        ) from exc

    set_stored_vector_count(sum(counts_by_doc.values()))
    backend_label = "faiss" if active_store is not None else "mongodb_numpy"
    logger.info(
        "Rebuilt knowledge base vector index.",
        extra={
            "vector_backend": backend_label,
            "documents_processed": len(all_docs),
            "chunks_reindexed": len(mapping),
            "embedding_dim": dim,
        },
    )
    return KnowledgeBaseRebuildResponse(
        documents_processed=len(all_docs),
        chunks_reindexed=len(mapping),
        vector_count=len(mapping),
        embedding_model=active_embedder.model_name,
        status="rebuilt",
    )
