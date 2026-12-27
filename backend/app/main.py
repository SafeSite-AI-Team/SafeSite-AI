"""FastAPI application entrypoint for SafeSite AI."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import PyMongoError

from app.api.v1.health import get_db_manager, health_check
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.database import MongoDBManager, db_manager
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.core.metrics import (
    METRICS_ROUTE_PATH,
    normalize_route_label,
    record_auth_rate_limited,
    record_http_request,
    render_metrics,
    verify_metrics_bearer_token,
)
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.remote_write import remote_write_pusher
from app.schemas.health import HealthResponse, RootResponse
from app.services.db_init import (
    ensure_ai_rag_indexes,
    ensure_auth_indexes,
    ensure_vision_indexes,
    initialize_database,
)
from app.services.document_service import sync_stored_vector_count_metric
from app.workers.manager import worker_manager

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Manage startup initialization and clean shutdown of shared resources."""
    settings = get_settings()
    configure_logging(log_level=settings.log_level, log_format=settings.log_format)

    storage_status = settings.ensure_storage_dirs()
    logger.info(
        "Starting SafeSite AI backend.",
        extra={
            "version": settings.app_version,
            "environment": settings.app_env,
            "storage_ready": all(storage_status.values()),
        },
    )

    if settings.mongodb_configured:
        db_status = db_manager.verify_connection()
        if db_status.status == "connected":
            try:
                db = db_manager.get_database()
                initialize_database(db)
                ensure_auth_indexes(db)
                ensure_vision_indexes(db)
                ensure_ai_rag_indexes(db)
                sync_stored_vector_count_metric(db)
            except PyMongoError as exc:
                logger.error(
                    "MongoDB schema initialization failed.",
                    extra={"database": settings.mongodb_db_name, "error_type": type(exc).__name__},
                )
    else:
        logger.warning("MongoDB URI is empty; database endpoints will return 503 until configured.")

    remote_write_pusher.start(settings)

    yield

    remote_write_pusher.stop(flush=True)
    worker_manager.shutdown_all()
    db_manager.close()
    logger.info("SafeSite AI backend shutdown complete.")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory creating a configured FastAPI instance."""
    cfg = settings if settings is not None else get_settings()
    configure_logging(log_level=cfg.log_level, log_format=cfg.log_format)

    expose_docs = cfg.app_env != "production" or cfg.debug
    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Intelligent construction-site safety monitoring and incident management API. "
            "Phase 4: Generative AI, RAG, Safety Chatbot & Intelligent Reporting."
        ),
        docs_url="/docs" if expose_docs else None,
        redoc_url="/redoc" if expose_docs else None,
        openapi_url="/openapi.json" if expose_docs else None,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=cfg.cors_allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After", "Content-Disposition"],
    )

    auth_limiter = SlidingWindowRateLimiter()
    application.state.auth_rate_limiter = auth_limiter
    auth_limited_paths = frozenset(
        {
            f"{cfg.api_v1_prefix}/auth/login",
            f"{cfg.api_v1_prefix}/auth/register",
        }
    )

    @application.middleware("http")
    async def request_logging_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        from fastapi.responses import JSONResponse  # noqa: PLC0415

        incoming_id = request.headers.get("X-Request-ID")
        req_id = incoming_id.strip() if incoming_id and incoming_id.strip() else str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        started = time.perf_counter()

        try:
            if (
                cfg.auth_rate_limit_enabled
                and request.method == "POST"
                and request.url.path in auth_limited_paths
            ):
                client_ip = request.client.host if request.client else "unknown"
                allowed, retry_after = auth_limiter.allow(
                    f"{client_ip}:{request.url.path}",
                    max_requests=cfg.auth_rate_limit_max_requests,
                    window_seconds=cfg.auth_rate_limit_window_seconds,
                )
                if not allowed:
                    duration_s = time.perf_counter() - started
                    duration_ms = round(duration_s * 1000, 2)
                    record_auth_rate_limited(request.url.path)
                    record_http_request(
                        method=request.method,
                        route=request.url.path,
                        status_code=429,
                        duration_seconds=duration_s,
                    )
                    logger.warning(
                        "HTTP request rate-limited.",
                        extra={
                            "method": request.method,
                            "path": request.url.path,
                            "status_code": 429,
                            "duration_ms": duration_ms,
                        },
                    )
                    return JSONResponse(
                        status_code=429,
                        headers={
                            "Retry-After": str(retry_after),
                            "X-Request-ID": req_id,
                            "X-Content-Type-Options": "nosniff",
                            "X-Frame-Options": "DENY",
                            "Referrer-Policy": "strict-origin-when-cross-origin",
                            "Cache-Control": "no-store",
                        },
                        content={
                            "error": {
                                "code": "rate_limit_exceeded",
                                "message": "Too many authentication requests. Please retry later.",
                                "request_id": req_id,
                            }
                        },
                    )

            try:
                response = await call_next(request)
            except Exception:
                duration_s = time.perf_counter() - started
                record_http_request(
                    method=request.method,
                    route=normalize_route_label(request.scope, api_prefix=cfg.api_v1_prefix),
                    status_code=500,
                    duration_seconds=duration_s,
                )
                raise
            duration_s = time.perf_counter() - started
            duration_ms = round(duration_s * 1000, 2)
            record_http_request(
                method=request.method,
                route=normalize_route_label(request.scope, api_prefix=cfg.api_v1_prefix),
                status_code=response.status_code,
                duration_seconds=duration_s,
            )
            response.headers["X-Request-ID"] = req_id
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
            response.headers.setdefault(
                "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
            )
            if request.url.path.startswith(cfg.api_v1_prefix):
                response.headers.setdefault("Cache-Control", "no-store")
            logger.info(
                "HTTP request completed.",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(application)
    application.include_router(api_v1_router, prefix=cfg.api_v1_prefix)

    @application.get(
        "/",
        response_model=RootResponse,
        tags=["Root"],
        summary="API root metadata",
    )
    async def root(current_settings: Settings = Depends(get_settings)) -> RootResponse:
        return RootResponse(
            service=current_settings.app_name,
            version=current_settings.app_version,
            environment=current_settings.app_env,
            status="running",
            api_v1_prefix=current_settings.api_v1_prefix,
            docs_url=application.docs_url,
        )

    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["Health"],
        summary="Service health check (root alias)",
    )
    async def root_health_check(
        current_settings: Settings = Depends(get_settings),
        manager: MongoDBManager = Depends(get_db_manager),
    ) -> HealthResponse:
        return await health_check(settings=current_settings, manager=manager)

    @application.get(
        METRICS_ROUTE_PATH,
        include_in_schema=False,
    )
    async def prometheus_metrics(request: Request) -> Response:
        from fastapi.responses import JSONResponse  # noqa: PLC0415

        expected_token = cfg.metrics_token.get_secret_value().strip()
        if not cfg.metrics_enabled or not expected_token:
            return JSONResponse(
                status_code=404,
                content={
                    "error": {
                        "code": "metrics_disabled",
                        "message": "Metrics endpoint is disabled.",
                    }
                },
            )
        if not verify_metrics_bearer_token(request.headers.get("Authorization"), expected_token):
            return JSONResponse(
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
                content={
                    "error": {
                        "code": "unauthorized",
                        "message": "Valid bearer token required.",
                    }
                },
            )
        payload, media_type = render_metrics()
        return Response(
            content=payload,
            media_type=media_type,
            headers={"Cache-Control": "no-store"},
        )

    return application


app = create_app()
