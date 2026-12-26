"""Deterministic daily and weekly safety reporting endpoints with optional Groq narratives."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from pymongo.database import Database

from app.ai.groq_client import LLMProvider
from app.api.v1.ai import get_llm_provider
from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.dependencies import require_supervisor_or_admin
from app.models.enums import ReportPeriod
from app.schemas.common import PaginatedResponse
from app.schemas.report import ReportGenerateRequest, ReportResponse
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["Safety Reports"])


@router.post(
    "/daily",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a deterministic daily safety report (UTC day window)",
)
async def generate_daily_report(
    options: ReportGenerateRequest = ReportGenerateRequest(),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    llm: LLMProvider | None = Depends(get_llm_provider),
) -> ReportResponse:
    return report_service.generate_report(
        db,
        period=ReportPeriod.DAILY,
        options=options,
        current_user=current_user,
        settings=settings,
        llm=llm,
    )


@router.post(
    "/weekly",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a deterministic weekly safety report (UTC Monday-to-Sunday window)",
)
async def generate_weekly_report(
    options: ReportGenerateRequest = ReportGenerateRequest(),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
    llm: LLMProvider | None = Depends(get_llm_provider),
) -> ReportResponse:
    return report_service.generate_report(
        db,
        period=ReportPeriod.WEEKLY,
        options=options,
        current_user=current_user,
        settings=settings,
        llm=llm,
    )


@router.get(
    "",
    response_model=PaginatedResponse[ReportResponse],
    summary="List generated safety reports authorized for the current user",
)
async def list_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    period: ReportPeriod | None = Query(default=None),
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> PaginatedResponse[ReportResponse]:
    return report_service.list_reports(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        period=period,
    )


@router.get(
    "/{report_id}",
    response_model=ReportResponse,
    summary="Retrieve a generated safety report",
)
async def get_report(
    report_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    db: Database[Any] = Depends(get_database),
) -> ReportResponse:
    return report_service.get_report(db, report_id, current_user)


@router.get(
    "/{report_id}/download",
    summary="Download authorized safety report JSON artifact",
)
async def download_report(
    report_id: str,
    current_user: dict[str, Any] = Depends(require_supervisor_or_admin),
    settings: Settings = Depends(get_settings),
    db: Database[Any] = Depends(get_database),
) -> FileResponse:
    file_path = report_service.get_report_download_file(
        db,
        report_id=report_id,
        current_user=current_user,
        settings=settings,
    )
    return FileResponse(path=file_path, media_type="application/json", filename=file_path.name)
