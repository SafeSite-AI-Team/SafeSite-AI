"""Groq AI status and grounded construction-safety chatbot endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pymongo.database import Database

from app.ai.groq_client import LLMProvider, inspect_groq_status
from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.dependencies import require_supervisor_or_admin
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import FAISSVectorStore
from app.schemas.ai import ChatRequest, ChatResponse, GroqStatusResponse
from app.services import ai_service

router = APIRouter(prefix="/ai", tags=["Generative AI & Chatbot"])


def get_llm_provider() -> LLMProvider | None:
    """Dependency hook allowing tests to inject mocked LLM providers cleanly."""
    return None


def get_embedding_provider() -> EmbeddingProvider | None:
    """Dependency hook allowing tests to inject mocked embedding providers cleanly."""
    return None


def get_vector_store() -> FAISSVectorStore | None:
    """Dependency hook allowing tests to inject isolated FAISS vector stores cleanly."""
    return None


@router.get(
    "/status",
    response_model=GroqStatusResponse,
    summary="Inspect Groq AI configuration readiness",
    description="Reports truthfully whether GROQ_API_KEY, GROQ_MODEL, and the SDK are ready.",
)
async def get_ai_status(
    _: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
) -> GroqStatusResponse:
    return GroqStatusResponse(**inspect_groq_status(settings))


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Ask the grounded construction-safety chatbot",
    description=(
        "Retrieves authorized document chunks from FAISS (when indexed) and generates "
        "a grounded response via Groq Cloud with source references."
    ),
)
async def chat_with_safety_assistant(
    payload: ChatRequest,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    llm: LLMProvider | None = Depends(get_llm_provider),
    embedder: EmbeddingProvider | None = Depends(get_embedding_provider),
    vector_store: FAISSVectorStore | None = Depends(get_vector_store),
) -> ChatResponse:
    return ai_service.answer_safety_question(
        db,
        payload=payload,
        current_user=current_user,
        settings=settings,
        llm=llm,
        embedder=embedder,
        vector_store=vector_store,
    )
