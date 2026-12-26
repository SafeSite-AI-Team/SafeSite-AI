"""Incident retrieval, status management, and protected evidence endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pymongo.database import Database

from app.ai.groq_client import LLMProvider
from app.api.v1.ai import get_embedding_provider, get_llm_provider, get_vector_store
from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.dependencies import require_supervisor_or_admin
from app.models.enums import IncidentEventType, IncidentStatus, RuleSeverity
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import FAISSVectorStore
from app.schemas.ai import IncidentExplainRequest, IncidentExplanationResponse
from app.schemas.common import PaginatedResponse
from app.schemas.incident import (
    EvidenceResponse,
    IncidentResponse,
    IncidentStatusUpdateRequest,
)
from app.services import ai_service, incident_service

router = APIRouter(prefix="/incidents", tags=["Incidents & Evidence"])


@router.get(
    "",
    response_model=PaginatedResponse[IncidentResponse],
    summary="List safety incidents scoped to authorized cameras",
)
async def list_incidents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    camera_id: str | None = Query(default=None),
    video_id: str | None = Query(default=None),
    event_type: IncidentEventType | None = Query(default=None),
    severity: RuleSeverity | None = Query(default=None),
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> PaginatedResponse[IncidentResponse]:
    return incident_service.list_incidents(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        camera_id=camera_id,
        video_id=video_id,
        event_type=event_type,
        severity=severity,
        status_filter=status_filter,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
    summary="Get safety incident details",
)
async def get_incident(
    incident_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> IncidentResponse:
    return incident_service.get_incident(db, incident_id, current_user)


@router.patch(
    "/{incident_id}/status",
    response_model=IncidentResponse,
    summary="Update incident workflow status",
)
async def update_incident_status(
    incident_id: str,
    payload: IncidentStatusUpdateRequest,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> IncidentResponse:
    return incident_service.update_incident_status(db, incident_id, payload.status, current_user)


@router.get(
    "/{incident_id}/evidence",
    response_model=list[EvidenceResponse],
    summary="List evidence metadata linked to an incident",
)
async def list_incident_evidence(
    incident_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> list[EvidenceResponse]:
    return incident_service.list_incident_evidence(db, incident_id, current_user)


@router.get(
    "/{incident_id}/evidence/{evidence_id}/file",
    summary="Download protected evidence image file",
    responses={
        200: {"content": {"image/jpeg": {}, "image/png": {}}},
        403: {"description": "Forbidden — user not authorized for this camera."},
        404: {"description": "Evidence record or image file not found."},
    },
)
async def download_evidence_file(
    incident_id: str,
    evidence_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
) -> FileResponse:
    file_path, media_type = incident_service.get_evidence_file(
        db,
        incident_id=incident_id,
        evidence_id=evidence_id,
        current_user=current_user,
        settings=settings,
    )
    return FileResponse(path=file_path, media_type=media_type, filename=file_path.name)


@router.post(
    "/{incident_id}/explain",
    response_model=IncidentExplanationResponse,
    summary="Generate (or return cached) grounded AI explanation for a verified incident",
)
async def explain_incident(
    incident_id: str,
    options: IncidentExplainRequest = IncidentExplainRequest(),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    llm: LLMProvider | None = Depends(get_llm_provider),
    embedder: EmbeddingProvider | None = Depends(get_embedding_provider),
    vector_store: FAISSVectorStore | None = Depends(get_vector_store),
) -> IncidentExplanationResponse:
    return ai_service.explain_incident(
        db,
        incident_id=incident_id,
        options=options,
        current_user=current_user,
        settings=settings,
        llm=llm,
        embedder=embedder,
        vector_store=vector_store,
    )


@router.get(
    "/{incident_id}/explanation",
    response_model=IncidentExplanationResponse,
    summary="Retrieve stored AI explanation for a verified incident",
)
async def get_incident_explanation(
    incident_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> IncidentExplanationResponse:
    return ai_service.get_incident_explanation(
        db,
        incident_id=incident_id,
        current_user=current_user,
    )
