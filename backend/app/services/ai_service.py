"""Grounded AI services: RAG construction safety chatbot and incident explanations."""

from __future__ import annotations

import json
import logging
from typing import Any

from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.ai.groq_client import (
    GroqService,
    LLMNotConfiguredError,
    LLMProvider,
    LLMRateLimitError,
    LLMUnavailableError,
)
from app.ai.prompts import (
    CHATBOT_SYSTEM_PROMPT,
    INCIDENT_EXPLANATION_SYSTEM_PROMPT,
    format_rag_context,
    neutralize_untrusted_text,
)
from app.core.config import Settings
from app.core.exceptions import (
    AppException,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.metrics import llm_feature_ctx
from app.models.common import (
    INCIDENT_EXPLANATIONS_COLLECTION,
    SAFETY_RULES_COLLECTION,
    serialize_id,
)
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import FAISSVectorStore
from app.schemas.ai import (
    ChatRequest,
    ChatResponse,
    IncidentExplainRequest,
    IncidentExplanationResponse,
    SourceReference,
)
from app.services import document_service, incident_service
from app.utils import utc_now

logger = logging.getLogger(__name__)


def _handle_llm_error(exc: Exception) -> None:
    if isinstance(exc, LLMRateLimitError):
        raise AppException(
            message=str(exc),
            status_code=429,
            error_code="llm_rate_limited",
        ) from exc
    if isinstance(exc, (LLMNotConfiguredError, LLMUnavailableError)):
        raise ServiceUnavailableError(message=str(exc)) from exc
    raise exc


def _serialize_explanation(
    doc: dict[str, Any], *, cached: bool = False
) -> IncidentExplanationResponse:
    raw_sources = doc.get("sources") or []
    sources = [SourceReference(**src) for src in raw_sources]
    return IncidentExplanationResponse(
        id=serialize_id(doc["_id"]),
        incident_id=doc["incident_id"],
        camera_id=doc["camera_id"],
        event_type=doc["event_type"],
        severity=doc["severity"],
        incident_summary=dict(doc.get("incident_summary") or {}),
        rule_details=doc.get("rule_details"),
        explanation=doc["explanation"],
        sources=sources,
        grounded_in_documents=bool(doc.get("grounded_in_documents", False)),
        retrieval_status=str(doc.get("retrieval_status", "unknown")),
        retrieval_warning=doc.get("retrieval_warning"),
        model=str(doc.get("model", "unknown")),
        cached=cached,
        generated_at=doc["generated_at"],
        generated_by=str(doc.get("generated_by", "")),
    )


def answer_safety_question(
    db: Database[Any],
    *,
    payload: ChatRequest,
    current_user: dict[str, Any],
    settings: Settings,
    llm: LLMProvider | None = None,
    embedder: EmbeddingProvider | None = None,
    vector_store: FAISSVectorStore | None = None,
) -> ChatResponse:
    """Answer a construction safety question grounded in authorized RAG excerpts."""
    active_llm = llm or GroqService(settings)
    if not active_llm.is_configured:
        raise ServiceUnavailableError(
            message="Groq AI is not configured. Set GROQ_API_KEY and GROQ_MODEL in backend/.env."
        )

    sources, retrieval_status, retrieval_warning = document_service.retrieve_relevant_chunks(
        db,
        query_text=payload.question,
        current_user=current_user,
        settings=settings,
        top_k=payload.top_k,
        min_score=payload.min_score,
        embedder=embedder,
        vector_store=vector_store,
    )

    context_block = format_rag_context([s.model_dump() for s in sources])

    # Cap conversation history to preserve prompt budget and prevent context overflow.
    max_history = settings.chat_max_history_messages
    trimmed_history = payload.history[-max_history:] if max_history > 0 else []
    messages: list[dict[str, str]] = [
        {"role": msg.role, "content": neutralize_untrusted_text(msg.content)}
        for msg in trimmed_history
    ]
    user_turn = (
        f"{context_block}\n\n"
        f"Supervisor question: {payload.question.strip()}\n"
        "Answer clearly, citing uploaded sources where available, and explicitly note when "
        "uploaded documents do not cover the question."
    )
    messages.append({"role": "user", "content": user_turn})

    feature_token = llm_feature_ctx.set("chat")
    try:
        llm_result = active_llm.generate(
            system_prompt=CHATBOT_SYSTEM_PROMPT,
            messages=messages,
        )
    except Exception as exc:
        _handle_llm_error(exc)
        raise
    finally:
        llm_feature_ctx.reset(feature_token)

    return ChatResponse(
        answer=llm_result.content,
        model=llm_result.model,
        grounded_in_documents=len(sources) > 0,
        retrieval_status=retrieval_status,
        retrieval_warning=retrieval_warning,
        sources=sources,
        latency_ms=llm_result.latency_ms,
        usage=llm_result.usage,
    )


def get_incident_explanation(
    db: Database[Any],
    *,
    incident_id: str,
    current_user: dict[str, Any],
) -> IncidentExplanationResponse:
    """Retrieve a previously stored AI explanation after enforcing incident RBAC."""
    # Enforces existence + camera authorization.
    incident_service.get_incident(db, incident_id, current_user)
    try:
        doc = db[INCIDENT_EXPLANATIONS_COLLECTION].find_one({"incident_id": incident_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while fetching incident explanation."
        ) from exc

    if doc is None:
        raise NotFoundError(
            message=f"No AI explanation has been generated yet for incident '{incident_id}'."
        )
    return _serialize_explanation(doc, cached=True)


def explain_incident(
    db: Database[Any],
    *,
    incident_id: str,
    options: IncidentExplainRequest,
    current_user: dict[str, Any],
    settings: Settings,
    llm: LLMProvider | None = None,
    embedder: EmbeddingProvider | None = None,
    vector_store: FAISSVectorStore | None = None,
) -> IncidentExplanationResponse:
    """Generate (or return cached) grounded AI explanation for a verified Phase 3 incident."""
    incident = incident_service.get_incident(db, incident_id, current_user)

    if not options.force_regenerate:
        try:
            existing = db[INCIDENT_EXPLANATIONS_COLLECTION].find_one({"incident_id": incident_id})
        except PyMongoError as exc:
            raise ServiceUnavailableError(
                message="Database error while checking existing explanation."
            ) from exc
        if existing is not None:
            return _serialize_explanation(existing, cached=True)

    active_llm = llm or GroqService(settings)
    if not active_llm.is_configured:
        raise ServiceUnavailableError(
            message="Groq AI is not configured. Set GROQ_API_KEY and GROQ_MODEL in backend/.env."
        )

    rule_details: dict[str, Any] | None = None
    try:
        rule_doc = db[SAFETY_RULES_COLLECTION].find_one({"rule_id": incident.rule_id})
        if rule_doc is not None:
            rule_details = {
                "rule_id": rule_doc.get("rule_id"),
                "rule_name": rule_doc.get("rule_name"),
                "rule_type": rule_doc.get("rule_type"),
                "severity": rule_doc.get("severity"),
                "description": rule_doc.get("description"),
            }
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while loading safety rule details."
        ) from exc

    query_text = (
        f"{incident.event_type.value.replace('_', ' ')} "
        f"{incident.rule_name} construction safety corrective action supervisor follow-up"
    )
    sources, retrieval_status, retrieval_warning = document_service.retrieve_relevant_chunks(
        db,
        query_text=query_text,
        current_user=current_user,
        settings=settings,
        top_k=options.top_k or settings.rag_top_k,
        embedder=embedder,
        vector_store=vector_store,
    )

    incident_summary = {
        "incident_id": incident.incident_id,
        "event_type": incident.event_type.value,
        "status": incident.status.value,
        "severity": incident.severity.value,
        "camera_id": incident.camera_id,
        "video_id": incident.video_id,
        "zone_id": incident.zone_id,
        "timestamp": incident.timestamp.isoformat(),
        "frame_index": incident.frame_index,
        "timestamp_seconds": incident.timestamp_seconds,
        "observed_detection": {
            "confidence": incident.confidence,
            "temporary_track_id": incident.track_id,
            "track_id_note": "Temporary visual track ID only — NOT a verified worker identity.",
            "bbox": incident.bbox,
            "model_name": incident.processing_metadata.get("model_name"),
        },
        "deterministic_rule": {
            "rule_id": incident.rule_id,
            "rule_name": incident.rule_name,
            "details": incident.details,
        },
    }

    context_block = format_rag_context([s.model_dump() for s in sources])
    user_prompt = (
        "VERIFIED_INCIDENT_JSON:\n"
        f"{json.dumps(incident_summary, indent=2)}\n\n"
        f"RULE_CONFIG_JSON:\n{json.dumps(rule_details, indent=2)}\n\n"
        f"{context_block}\n\n"
        "Explain this verified incident following the required sections."
    )

    feature_token = llm_feature_ctx.set("incident_explanation")
    try:
        llm_result = active_llm.generate(
            system_prompt=INCIDENT_EXPLANATION_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )
    except Exception as exc:
        _handle_llm_error(exc)
        raise
    finally:
        llm_feature_ctx.reset(feature_token)

    now = utc_now()
    explanation_doc: dict[str, Any] = {
        "incident_id": incident.incident_id,
        "camera_id": incident.camera_id,
        "event_type": incident.event_type.value,
        "severity": incident.severity.value,
        "incident_summary": incident_summary,
        "rule_details": rule_details,
        "explanation": llm_result.content,
        "sources": [s.model_dump() for s in sources],
        "grounded_in_documents": len(sources) > 0,
        "retrieval_status": retrieval_status,
        "retrieval_warning": retrieval_warning,
        "model": llm_result.model,
        "generated_at": now,
        "generated_by": serialize_id(current_user["_id"]),
    }

    try:
        existing = db[INCIDENT_EXPLANATIONS_COLLECTION].find_one(
            {"incident_id": incident.incident_id}
        )
        if existing is not None:
            db[INCIDENT_EXPLANATIONS_COLLECTION].update_one(
                {"_id": existing["_id"]},
                {"$set": explanation_doc},
            )
            explanation_doc["_id"] = existing["_id"]
        else:
            ins = db[INCIDENT_EXPLANATIONS_COLLECTION].insert_one(explanation_doc)
            explanation_doc["_id"] = ins.inserted_id
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while storing incident explanation."
        ) from exc

    logger.info(
        "Generated AI explanation for incident.",
        extra={"incident_id": incident.incident_id, "grounded": len(sources) > 0},
    )
    return _serialize_explanation(explanation_doc, cached=False)
