"""Pydantic schemas for Groq status, RAG safety chatbot, and incident explanations."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class GroqStatusResponse(BaseModel):
    """Truthful configuration readiness for Groq Cloud (never exposes secrets)."""

    status: str
    configured: bool
    api_key_set: bool
    model: str | None = None
    sdk_installed: bool
    timeout_seconds: float
    max_retries: int
    message: str


class SourceReference(BaseModel):
    """Retrieved document chunk reference attached to RAG answers and explanations."""

    document_id: str
    document_title: str
    chunk_id: str
    chunk_index: int
    page_number: int | None = None
    score: float
    snippet: str


class ChatMessageInput(BaseModel):
    """Single historical conversation turn passed by the caller."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    """Question payload for the authenticated construction safety chatbot."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=2, max_length=2000)
    history: list[ChatMessageInput] = Field(default_factory=list, max_length=20)
    top_k: int | None = Field(default=None, ge=1, le=15)
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)


class ChatResponse(BaseModel):
    """Grounded chatbot response including retrieval status and source references."""

    answer: str
    model: str
    grounded_in_documents: bool
    retrieval_status: str
    retrieval_warning: str | None = None
    sources: list[SourceReference] = Field(default_factory=list)
    latency_ms: float
    usage: dict[str, int] | None = None


class IncidentExplainRequest(BaseModel):
    """Options for generating or regenerating an AI explanation for a verified incident."""

    model_config = ConfigDict(extra="forbid")

    force_regenerate: bool = False
    top_k: int | None = Field(default=None, ge=1, le=10)


class IncidentExplanationResponse(BaseModel):
    """Stored AI explanation grounded in verified Phase 3 incident data and RAG sources."""

    model_config = ConfigDict(extra="ignore")

    id: str
    incident_id: str
    camera_id: str
    event_type: str
    severity: str
    incident_summary: dict[str, Any]
    rule_details: dict[str, Any] | None = None
    explanation: str
    sources: list[SourceReference] = Field(default_factory=list)
    grounded_in_documents: bool
    retrieval_status: str
    retrieval_warning: str | None = None
    model: str
    cached: bool = False
    generated_at: datetime
    generated_by: str
