"""Pydantic schemas for safety document upload, chunk metadata, and RAG indexing status."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DocumentAccessScope, DocumentStatus


class DocumentResponse(BaseModel):
    """Public metadata for an uploaded safety document (never exposes server paths)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    document_id: str
    title: str
    description: str | None = None
    original_filename: str
    content_type: str
    file_extension: str
    size_bytes: int
    sha256: str
    access_scope: DocumentAccessScope
    status: DocumentStatus
    page_count: int | None = None
    char_count: int = 0
    chunk_count: int = 0
    indexed_chunk_count: int = 0
    truncated: bool = False
    warnings: list[str] = Field(default_factory=list)
    error_message: str | None = None
    uploaded_by: str
    created_at: datetime
    updated_at: datetime
    indexed_at: datetime | None = None


class KnowledgeBaseStatusResponse(BaseModel):
    """Truthful status of FAISS index, embeddings runtime, and MongoDB chunk counts."""

    faiss: dict[str, Any]
    embeddings: dict[str, Any]
    documents_total: int
    documents_indexed: int
    documents_extracted_only: int
    documents_ocr_required: int
    chunks_in_db: int
    chunks_indexed_in_db: int
    consistent_with_db: bool


class KnowledgeBaseRebuildResponse(BaseModel):
    """Summary returned after rebuilding the FAISS index from MongoDB chunks."""

    documents_processed: int
    chunks_reindexed: int
    vector_count: int
    embedding_model: str
    status: str
