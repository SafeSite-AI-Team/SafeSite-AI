"""Deterministic daily/weekly safety report service with optional Groq narratives."""

from __future__ import annotations

import json
import logging
import os
import uuid
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.ai.groq_client import (
    GroqService,
    LLMNotConfiguredError,
    LLMProvider,
    LLMRateLimitError,
    LLMUnavailableError,
)
from app.ai.prompts import REPORT_NARRATIVE_SYSTEM_PROMPT
from app.core.config import Settings
from app.core.dependencies import ensure_camera_access, is_admin
from app.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.metrics import llm_feature_ctx
from app.models.common import (
    CAMERAS_COLLECTION,
    INCIDENTS_COLLECTION,
    REPORTS_COLLECTION,
    serialize_id,
)
from app.models.enums import ReportPeriod
from app.schemas.common import PaginatedResponse
from app.schemas.report import (
    ReportGenerateRequest,
    ReportResponse,
    ReportStatisticsSchema,
)
from app.services.pagination import build_paginated_response
from app.utils import utc_now

logger = logging.getLogger(__name__)


def resolve_safe_report_path(reports_dir: Path, stored_filename: str) -> Path:
    """Resolve a stored report artifact strictly inside ``reports_dir``."""
    base = reports_dir.resolve()
    target = (base / stored_filename).resolve()
    if base not in target.parents and target != base:
        raise BadRequestError(message="Invalid stored report path.")
    return target


def compute_report_window(
    period: ReportPeriod,
    target_date: date | None = None,
) -> tuple[datetime, datetime]:
    """Compute timezone-aware UTC ``[start, end)`` boundaries for DAILY or WEEKLY reports."""
    ref_day = target_date or utc_now().date()
    if period == ReportPeriod.DAILY:
        start = datetime(ref_day.year, ref_day.month, ref_day.day, tzinfo=UTC)
        return start, start + timedelta(days=1)

    monday = ref_day - timedelta(days=ref_day.weekday())
    start = datetime(monday.year, monday.month, monday.day, tzinfo=UTC)
    return start, start + timedelta(days=7)


def _authorized_camera_ids(db: Database[Any], current_user: dict[str, Any]) -> list[str]:
    uid = serialize_id(current_user["_id"])
    try:
        docs = db[CAMERAS_COLLECTION].find({"assigned_supervisor_ids": uid}, {"camera_id": 1})
        return [str(d["camera_id"]) for d in docs]
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while resolving authorized cameras."
        ) from exc


def _compute_statistics(incidents: list[dict[str, Any]]) -> ReportStatisticsSchema:
    event_counter: Counter[str] = Counter()
    severity_counter: Counter[str] = Counter()
    camera_counter: Counter[str] = Counter()
    status_counter: Counter[str] = Counter()
    pattern_counter: Counter[tuple[str, str]] = Counter()

    for inc in incidents:
        ev = str(inc.get("event_type", "UNKNOWN"))
        sev = str(inc.get("severity", "UNKNOWN"))
        cam = str(inc.get("camera_id", "UNKNOWN"))
        st = str(inc.get("status", "UNKNOWN"))
        event_counter[ev] += 1
        severity_counter[sev] += 1
        camera_counter[cam] += 1
        status_counter[st] += 1
        pattern_counter[(cam, ev)] += 1

    repeated_patterns = [
        {"camera_id": cam, "event_type": ev, "count": count}
        for (cam, ev), count in pattern_counter.most_common()
        if count >= 2
    ]

    notes: list[str] = []
    if not incidents:
        notes.append("No verified incidents were recorded during this reporting window.")
        notes.append("Insufficient data to determine trends or repeated violation patterns.")
    elif not repeated_patterns:
        notes.append("No repeated (camera, event_type) violation patterns occurred in this period.")

    return ReportStatisticsSchema(
        total_incidents=len(incidents),
        by_event_type=dict(event_counter),
        by_severity=dict(severity_counter),
        by_camera=dict(camera_counter),
        by_status=dict(status_counter),
        repeated_patterns=repeated_patterns,
        data_notes=notes,
    )


def serialize_report(doc: dict[str, Any]) -> ReportResponse:
    """Serialize a MongoDB report record without exposing filesystem paths."""
    return ReportResponse(
        id=serialize_id(doc["_id"]),
        report_id=doc["report_id"],
        period=ReportPeriod(doc["period"]),
        period_start=doc["period_start"],
        period_end=doc["period_end"],
        camera_scope=doc.get("camera_scope"),
        statistics=ReportStatisticsSchema(**(doc.get("statistics") or {"total_incidents": 0})),
        narrative=doc.get("narrative"),
        narrative_status=str(doc.get("narrative_status", "skipped")),
        narrative_warning=doc.get("narrative_warning"),
        model=doc.get("model"),
        generated_by=str(doc.get("generated_by", "")),
        created_at=doc["created_at"],
    )


def generate_report(
    db: Database[Any],
    *,
    period: ReportPeriod,
    options: ReportGenerateRequest,
    current_user: dict[str, Any],
    settings: Settings,
    llm: LLMProvider | None = None,
) -> ReportResponse:
    """Compute verified MongoDB incident stats and optionally narrate with Groq."""
    period_start, period_end = compute_report_window(period, options.target_date)

    camera_scope: str | None = options.camera_id.strip() if options.camera_id else None
    allowed_cameras: list[str] | None = None

    if not is_admin(current_user):
        allowed_cameras = _authorized_camera_ids(db, current_user)
        if camera_scope is not None:
            camera_doc = db[CAMERAS_COLLECTION].find_one({"camera_id": camera_scope})
            if camera_doc is None:
                raise NotFoundError(message=f"Camera '{camera_scope}' not found.")
            ensure_camera_access(camera_doc, current_user)
        elif not allowed_cameras:
            # Supervisor has no cameras assigned -> report safely covers zero records.
            pass
    elif camera_scope is not None:
        if db[CAMERAS_COLLECTION].find_one({"camera_id": camera_scope}) is None:
            raise NotFoundError(message=f"Camera '{camera_scope}' not found.")

    try:
        query: dict[str, Any] = {}
        if camera_scope is not None:
            query["camera_id"] = camera_scope
        elif allowed_cameras is not None:
            query["camera_id"] = {"$in": allowed_cameras}
        all_candidates = list(db[INCIDENTS_COLLECTION].find(query))
    except PyMongoError as exc:
        raise ServiceUnavailableError(
            message="Database error while aggregating report incidents."
        ) from exc

    # Filter strictly by timezone-aware UTC [period_start, period_end) boundaries.
    incidents: list[dict[str, Any]] = []
    for inc in all_candidates:
        ts = inc.get("timestamp")
        if not isinstance(ts, datetime):
            continue
        ts_utc = ts.astimezone(UTC) if ts.tzinfo is not None else ts.replace(tzinfo=UTC)
        if period_start <= ts_utc < period_end:
            incidents.append(inc)

    stats = _compute_statistics(incidents)

    narrative: str | None = None
    narrative_status = "skipped"
    narrative_warning: str | None = None
    model_used: str | None = None

    if options.include_ai_narrative:
        active_llm = llm or GroqService(settings)
        if not active_llm.is_configured:
            narrative_status = "unavailable"
            narrative_warning = (
                "Groq AI is not configured; report contains verified deterministic statistics only."
            )
        else:
            payload = {
                "period": period.value,
                "period_start_utc": period_start.isoformat(),
                "period_end_utc": period_end.isoformat(),
                "camera_scope": camera_scope or "all_authorized_cameras",
                "verified_statistics": stats.model_dump(),
            }
            user_prompt = (
                "VERIFIED_REPORT_STATISTICS_JSON:\n"
                f"{json.dumps(payload, indent=2)}\n\n"
                "Write a concise safety narrative strictly from the verified statistics above."
            )
            feature_token = llm_feature_ctx.set("report_narrative")
            try:
                res = active_llm.generate(
                    system_prompt=REPORT_NARRATIVE_SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": user_prompt}],
                )
                narrative = res.content
                narrative_status = "generated"
                model_used = res.model
            except (LLMNotConfiguredError, LLMUnavailableError, LLMRateLimitError) as exc:
                narrative_status = "unavailable"
                narrative_warning = f"Narrative generation skipped: {exc}"
            finally:
                llm_feature_ctx.reset(feature_token)

    settings.ensure_storage_dirs()
    report_id = f"rep_{uuid.uuid4().hex}"
    now = utc_now()
    stored_filename = f"{report_id}.json"
    file_path = resolve_safe_report_path(settings.reports_dir, stored_filename)

    file_payload = {
        "report_id": report_id,
        "period": period.value,
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "camera_scope": camera_scope,
        "statistics": stats.model_dump(),
        "narrative": narrative,
        "narrative_status": narrative_status,
        "narrative_warning": narrative_warning,
        "model": model_used,
        "generated_by": serialize_id(current_user["_id"]),
        "created_at": now.isoformat(),
    }
    file_path.write_text(json.dumps(file_payload, indent=2), encoding="utf-8")

    record: dict[str, Any] = {
        "report_id": report_id,
        "period": period.value,
        "period_start": period_start,
        "period_end": period_end,
        "camera_scope": camera_scope,
        "allowed_cameras_snapshot": allowed_cameras,
        "is_global_scope": camera_scope is None and is_admin(current_user),
        "statistics": stats.model_dump(),
        "narrative": narrative,
        "narrative_status": narrative_status,
        "narrative_warning": narrative_warning,
        "model": model_used,
        "stored_filename": stored_filename,
        "generated_by": serialize_id(current_user["_id"]),
        "created_at": now,
    }
    try:
        ins = db[REPORTS_COLLECTION].insert_one(record)
        record["_id"] = ins.inserted_id
    except PyMongoError as exc:
        file_path.unlink(missing_ok=True)
        raise ServiceUnavailableError(message="Database error while saving safety report.") from exc

    logger.info(
        "Generated safety report.",
        extra={
            "report_id": report_id,
            "period": period.value,
            "total_incidents": stats.total_incidents,
            "narrative_status": narrative_status,
        },
    )
    return serialize_report(record)


def _authorize_report_access(doc: dict[str, Any], current_user: dict[str, Any]) -> None:
    if is_admin(current_user):
        return
    uid = serialize_id(current_user["_id"])
    if doc.get("generated_by") == uid:
        return
    if doc.get("is_global_scope", False):
        raise ForbiddenError(message="You do not have permission to view global admin reports.")
    raise ForbiddenError(message="You do not have permission to access this report.")


def list_reports(
    db: Database[Any],
    *,
    current_user: dict[str, Any],
    page: int = 1,
    page_size: int = 20,
    period: ReportPeriod | None = None,
) -> PaginatedResponse[ReportResponse]:
    """List safety reports authorized for the current user."""
    query: dict[str, Any] = {}
    if not is_admin(current_user):
        query["generated_by"] = serialize_id(current_user["_id"])
    if period is not None:
        query["period"] = period.value

    skip = (page - 1) * page_size
    try:
        col = db[REPORTS_COLLECTION]
        total = col.count_documents(query)
        cursor = col.find(query).sort("created_at", DESCENDING).skip(skip).limit(page_size)
        items = [serialize_report(doc) for doc in cursor]
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while listing reports.") from exc

    return build_paginated_response(items=items, total=total, page=page, page_size=page_size)


def _get_report_doc(db: Database[Any], report_id: str) -> dict[str, Any]:
    try:
        doc = db[REPORTS_COLLECTION].find_one({"report_id": report_id})
    except PyMongoError as exc:
        raise ServiceUnavailableError(message="Database error while fetching report.") from exc
    if doc is None:
        raise NotFoundError(message=f"Report '{report_id}' not found.")
    return doc


def get_report(
    db: Database[Any],
    report_id: str,
    current_user: dict[str, Any],
) -> ReportResponse:
    doc = _get_report_doc(db, report_id)
    _authorize_report_access(doc, current_user)
    return serialize_report(doc)


def _build_report_file_payload(doc: dict[str, Any]) -> dict[str, Any]:
    """Build the downloadable JSON artifact payload from a MongoDB report record."""

    def _iso(val: Any) -> str:
        return val.isoformat() if isinstance(val, datetime) else str(val)

    return {
        "report_id": str(doc["report_id"]),
        "period": str(doc["period"]),
        "period_start": _iso(doc["period_start"]),
        "period_end": _iso(doc["period_end"]),
        "camera_scope": doc.get("camera_scope"),
        "statistics": dict(doc.get("statistics") or {}),
        "narrative": doc.get("narrative"),
        "narrative_status": str(doc.get("narrative_status", "unavailable")),
        "narrative_warning": doc.get("narrative_warning"),
        "model": doc.get("model"),
        "generated_by": str(doc.get("generated_by", "")),
        "created_at": _iso(doc["created_at"]),
    }


def get_report_download_file(
    db: Database[Any],
    *,
    report_id: str,
    current_user: dict[str, Any],
    settings: Settings,
) -> Path:
    doc = _get_report_doc(db, report_id)
    _authorize_report_access(doc, current_user)
    stored_name = doc.get("stored_filename")
    if not stored_name:
        raise NotFoundError(message="Report artifact file reference is missing.")
    file_path = resolve_safe_report_path(settings.reports_dir, stored_name)
    if not file_path.is_file():
        # Free-tier / ephemeral-disk fallback: regenerate artifact atomically from MongoDB.
        settings.ensure_storage_dirs()
        payload = _build_report_file_payload(doc)
        tmp_path = file_path.with_name(f".{file_path.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp_path, file_path)
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            raise ServiceUnavailableError(
                message="Report artifact could not be regenerated on server storage."
            ) from exc
        logger.info(
            "Regenerated missing report artifact from MongoDB.",
            extra={"report_id": report_id},
        )
    return file_path
