"""Health and database connectivity endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.core.database import MongoDBManager, db_manager
from app.schemas.health import DatabaseHealthResponse, HealthResponse
from app.utils import utc_now

router = APIRouter(tags=["Health"])


def get_db_manager() -> MongoDBManager:
    """Dependency returning the active MongoDB manager (easy to override in tests)."""
    return db_manager


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service health check",
    description="Returns service liveness metadata, storage readiness, and last known DB state.",
)
async def health_check(
    settings: Settings = Depends(get_settings),
    manager: MongoDBManager = Depends(get_db_manager),
) -> HealthResponse:
    """Lightweight liveness check that does not block on external services."""
    storage_status = settings.ensure_storage_dirs()
    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=utc_now(),
        database_status=manager.last_status,
        storage=storage_status,
    )


@router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    summary="MongoDB Atlas connection check",
    description=(
        "Executes a live ping command against MongoDB Atlas. Returns HTTP 200 when connected, "
        "or HTTP 503 when unconfigured or unreachable."
    ),
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "MongoDB is unconfigured or unreachable.",
            "model": DatabaseHealthResponse,
        }
    },
)
async def database_health_check(
    response: Response,
    manager: MongoDBManager = Depends(get_db_manager),
) -> DatabaseHealthResponse:
    """Verify live MongoDB Atlas connectivity via ``ping``."""
    result = manager.verify_connection()
    if result.status != "connected":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return DatabaseHealthResponse(
        status=result.status,
        database=result.database,
        timestamp=utc_now(),
        latency_ms=result.latency_ms,
        error=result.error,
    )
