"""Safety knowledge document ingestion, listing, deletion, and FAISS KB management."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from pymongo.database import Database

from app.api.v1.ai import get_embedding_provider, get_vector_store
from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.dependencies import require_admin, require_supervisor_or_admin
from app.models.enums import DocumentAccessScope, DocumentStatus
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import FAISSVectorStore
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.document import (
    DocumentResponse,
    KnowledgeBaseRebuildResponse,
    KnowledgeBaseStatusResponse,
)
from app.services import document_service

router = APIRouter(prefix="/documents", tags=["Safety Documents & RAG"])


@router.get(
    "/knowledge-base/status",
    response_model=KnowledgeBaseStatusResponse,
    summary="Inspect FAISS index and embedding runtime status",
)
async def knowledge_base_status(
    _: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    vector_store: FAISSVectorStore | None = Depends(get_vector_store),
) -> KnowledgeBaseStatusResponse:
    return document_service.get_knowledge_base_status(
        db,
        settings=settings,
        vector_store=vector_store,
    )


@router.post(
    "/knowledge-base/rebuild",
    response_model=KnowledgeBaseRebuildResponse,
    summary="Rebuild the FAISS vector index from MongoDB chunks (Admin only)",
)
async def rebuild_knowledge_base(
    _: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    embedder: EmbeddingProvider | None = Depends(get_embedding_provider),
    vector_store: FAISSVectorStore | None = Depends(get_vector_store),
) -> KnowledgeBaseRebuildResponse:
    return document_service.rebuild_knowledge_base(
        db,
        settings=settings,
        embedder=embedder,
        vector_store=vector_store,
    )


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and ingest a PDF, DOCX, or TXT safety document (Admin only)",
)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None, max_length=160),
    description: str | None = Form(default=None, max_length=500),
    access_scope: DocumentAccessScope = Form(default=DocumentAccessScope.ALL_AUTHENTICATED),
    current_user: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    embedder: EmbeddingProvider | None = Depends(get_embedding_provider),
    vector_store: FAISSVectorStore | None = Depends(get_vector_store),
) -> DocumentResponse:
    return await document_service.upload_and_ingest_document(
        db,
        file=file,
        title=title,
        description=description,
        access_scope=access_scope,
        current_user=current_user,
        settings=settings,
        embedder=embedder,
        vector_store=vector_store,
    )


@router.get(
    "",
    response_model=PaginatedResponse[DocumentResponse],
    summary="List uploaded safety documents visible to the current user",
)
async def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: DocumentStatus | None = Query(default=None, alias="status"),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> PaginatedResponse[DocumentResponse]:
    return document_service.list_documents(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        status_filter=status_filter,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get safety document metadata and indexing status",
)
async def get_document(
    document_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> DocumentResponse:
    return document_service.get_document(db, document_id, current_user)


@router.delete(
    "/{document_id}",
    response_model=MessageResponse,
    summary="Delete a document, its chunks, and FAISS index entries (Admin only)",
)
async def delete_document(
    document_id: str,
    _: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    vector_store: FAISSVectorStore | None = Depends(get_vector_store),
) -> MessageResponse:
    msg = document_service.delete_document(
        db,
        document_id=document_id,
        settings=settings,
        vector_store=vector_store,
    )
    return MessageResponse(message=msg)
