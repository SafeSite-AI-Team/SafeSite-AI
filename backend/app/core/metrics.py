"""Prometheus metrics registry and fail-safe instrumentation helpers for SafeSite AI.

Design principles:
- Use a dedicated ``CollectorRegistry`` so repeated ``create_app()`` calls in tests
  never collide with global default collectors.
- Register ``ProcessCollector`` safely (exposes CPU & RSS memory on Linux/Render and
  degrades cleanly on non-procfs hosts such as Windows).
- Every recording helper swallows internal metric errors so monitoring failures can
  never interrupt API requests, LLM calls, or RAG retrieval.
- Normalize route labels to FastAPI path templates to prevent high-cardinality series.
"""

from __future__ import annotations

import hmac
import logging
import os
from contextvars import ContextVar
from typing import Any

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    ProcessCollector,
    generate_latest,
)

logger = logging.getLogger(__name__)

# Active LLM feature tag ("chat", "incident_explanation", "report_narrative", etc.).
llm_feature_ctx: ContextVar[str] = ContextVar("llm_feature", default="unspecified")

UNMATCHED_ROUTE_LABEL = "__unmatched__"
METRICS_ROUTE_PATH = "/metrics"

# Dedicated registry prevents duplicate collector registration in tests.
METRICS_REGISTRY = CollectorRegistry(auto_describe=True)

PROCESS_COLLECTOR_ACTIVE = False
if os.path.isdir("/proc"):
    try:
        ProcessCollector(registry=METRICS_REGISTRY)
        PROCESS_COLLECTOR_ACTIVE = True
    except Exception as exc:  # pragma: no cover - platform dependent
        logger.debug("ProcessCollector could not be registered: %s", type(exc).__name__)

# --- HTTP API Metrics ---
HTTP_REQUESTS_TOTAL = Counter(
    "safesite_http_requests_total",
    "Total HTTP API requests processed by SafeSite AI.",
    labelnames=("method", "route", "status_code"),
    registry=METRICS_REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "safesite_http_request_duration_seconds",
    "HTTP API request processing duration in seconds.",
    labelnames=("method", "route"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
    registry=METRICS_REGISTRY,
)

HTTP_ERRORS_TOTAL = Counter(
    "safesite_http_errors_total",
    "Total HTTP error responses (status >= 400, including early HTTP 429).",
    labelnames=("method", "route", "status_code"),
    registry=METRICS_REGISTRY,
)

APP_EXCEPTIONS_TOTAL = Counter(
    "safesite_app_exceptions_total",
    "Total handled application and unexpected exceptions.",
    labelnames=("error_code", "status_code"),
    registry=METRICS_REGISTRY,
)

AUTH_RATE_LIMITED_TOTAL = Counter(
    "safesite_auth_rate_limited_total",
    "Total authentication requests rejected with HTTP 429.",
    labelnames=("route",),
    registry=METRICS_REGISTRY,
)

# --- LLM / Groq API Usage Metrics ---
LLM_REQUESTS_TOTAL = Counter(
    "safesite_llm_requests_total",
    "Total Groq LLM completion requests by model, feature, and status.",
    labelnames=("model", "feature", "status"),
    registry=METRICS_REGISTRY,
)

LLM_REQUEST_DURATION_SECONDS = Histogram(
    "safesite_llm_request_duration_seconds",
    "Groq LLM completion latency in seconds.",
    labelnames=("model", "feature"),
    buckets=(0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0, 60.0),
    registry=METRICS_REGISTRY,
)

LLM_TOKENS_TOTAL = Counter(
    "safesite_llm_tokens_total",
    "Total LLM tokens consumed by model, feature, and token type.",
    labelnames=("model", "feature", "token_type"),
    registry=METRICS_REGISTRY,
)

LLM_ESTIMATED_COST_USD_TOTAL = Counter(
    "safesite_llm_estimated_cost_usd_total",
    "Estimated cumulative LLM API cost in USD (computed from configured per-1M token rates).",
    labelnames=("model", "feature"),
    registry=METRICS_REGISTRY,
)

# --- RAG Performance Metrics ---
RAG_RETRIEVAL_REQUESTS_TOTAL = Counter(
    "safesite_rag_retrieval_requests_total",
    "Total RAG retrieval attempts by outcome status.",
    labelnames=("status",),
    registry=METRICS_REGISTRY,
)

RAG_RETRIEVAL_DURATION_SECONDS = Histogram(
    "safesite_rag_retrieval_duration_seconds",
    "End-to-end RAG chunk retrieval duration in seconds.",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
    registry=METRICS_REGISTRY,
)

RAG_SOURCES_RETURNED = Histogram(
    "safesite_rag_sources_returned",
    "Number of document chunks returned per RAG retrieval.",
    buckets=(0, 1, 2, 3, 5, 10, 15),
    registry=METRICS_REGISTRY,
)

RAG_TOP_SCORE = Histogram(
    "safesite_rag_top_score",
    "Highest cosine similarity score returned by RAG retrieval.",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
    registry=METRICS_REGISTRY,
)

RAG_EMBEDDING_DURATION_SECONDS = Histogram(
    "safesite_rag_embedding_duration_seconds",
    "Embedding generation latency in seconds.",
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
    registry=METRICS_REGISTRY,
)

RAG_FAISS_VECTORS = Gauge(
    "safesite_rag_faiss_vectors",
    "Current number of vectors loaded in the local FAISS index.",
    registry=METRICS_REGISTRY,
)

RAG_STORED_VECTORS = Gauge(
    "safesite_rag_stored_vectors",
    "Current number of chunk embedding vectors persisted in MongoDB Atlas.",
    registry=METRICS_REGISTRY,
)


def normalize_route_label(
    scope: dict[str, Any],
    *,
    api_prefix: str = "",
    fallback_route: str | None = None,
) -> str:
    """Resolve a bounded, low-cardinality route template label from an ASGI request scope."""
    if fallback_route:
        return fallback_route
    route = scope.get("route")
    route_path = getattr(route, "path", None)
    if isinstance(route_path, str) and route_path.startswith("/"):
        prefix = api_prefix.rstrip("/")
        raw_path = str(scope.get("path") or "")
        # FastAPI >=0.168 nested routers expose sub-route paths without the mounted prefix.
        if prefix and raw_path.startswith(f"{prefix}/") and not route_path.startswith(prefix):
            return f"{prefix}{route_path}"
        root_path = str(scope.get("root_path") or "").rstrip("/")
        if root_path and not route_path.startswith(root_path):
            return f"{root_path}{route_path}"
        return route_path
    return UNMATCHED_ROUTE_LABEL


def record_http_request(
    *,
    method: str,
    route: str,
    status_code: int,
    duration_seconds: float,
) -> None:
    """Record HTTP request count, latency histogram, and error counter fail-safely."""
    try:
        if route == METRICS_ROUTE_PATH:
            return
        method_label = (method or "UNKNOWN").upper()[:16]
        route_label = (route or UNMATCHED_ROUTE_LABEL)[:128]
        status_label = str(int(status_code))
        HTTP_REQUESTS_TOTAL.labels(
            method=method_label, route=route_label, status_code=status_label
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=method_label, route=route_label
        ).observe(max(0.0, float(duration_seconds)))
        if int(status_code) >= 400:
            HTTP_ERRORS_TOTAL.labels(
                method=method_label, route=route_label, status_code=status_label
            ).inc()
    except Exception as exc:
        logger.debug("Failed to record HTTP metric: %s", type(exc).__name__)


def record_auth_rate_limited(route: str) -> None:
    """Increment auth HTTP 429 rate-limit counter fail-safely."""
    try:
        AUTH_RATE_LIMITED_TOTAL.labels(route=(route or UNMATCHED_ROUTE_LABEL)[:128]).inc()
    except Exception as exc:
        logger.debug("Failed to record rate-limit metric: %s", type(exc).__name__)


def record_app_exception(error_code: str, status_code: int) -> None:
    """Increment handled/unhandled exception counter fail-safely."""
    try:
        APP_EXCEPTIONS_TOTAL.labels(
            error_code=(error_code or "unknown")[:64],
            status_code=str(int(status_code)),
        ).inc()
    except Exception as exc:
        logger.debug("Failed to record exception metric: %s", type(exc).__name__)


def record_llm_call(
    *,
    model: str,
    feature: str | None = None,
    status: str,
    duration_seconds: float | None = None,
    usage: dict[str, int] | None = None,
    input_cost_per_1m_tokens: float = 0.0,
    output_cost_per_1m_tokens: float = 0.0,
) -> None:
    """Record LLM request count, latency, token counts, and estimated USD cost fail-safely."""
    try:
        model_label = (model or "unknown")[:64]
        feature_label = (feature or llm_feature_ctx.get() or "unspecified")[:48]
        status_label = (status or "error")[:32]
        LLM_REQUESTS_TOTAL.labels(
            model=model_label, feature=feature_label, status=status_label
        ).inc()
        if duration_seconds is not None:
            LLM_REQUEST_DURATION_SECONDS.labels(
                model=model_label, feature=feature_label
            ).observe(max(0.0, float(duration_seconds)))
        if usage:
            prompt_tokens = max(0, int(usage.get("prompt_tokens", 0) or 0))
            completion_tokens = max(0, int(usage.get("completion_tokens", 0) or 0))
            total_tokens = max(0, int(usage.get("total_tokens", 0) or 0))
            if prompt_tokens:
                LLM_TOKENS_TOTAL.labels(
                    model=model_label, feature=feature_label, token_type="prompt"
                ).inc(prompt_tokens)
            if completion_tokens:
                LLM_TOKENS_TOTAL.labels(
                    model=model_label, feature=feature_label, token_type="completion"
                ).inc(completion_tokens)
            if total_tokens:
                LLM_TOKENS_TOTAL.labels(
                    model=model_label, feature=feature_label, token_type="total"
                ).inc(total_tokens)
            cost_usd = (
                (prompt_tokens / 1_000_000.0) * max(0.0, float(input_cost_per_1m_tokens))
                + (completion_tokens / 1_000_000.0) * max(0.0, float(output_cost_per_1m_tokens))
            )
            # Always initialize the series (even at 0.0 on free tier) so Grafana avoids "No data".
            LLM_ESTIMATED_COST_USD_TOTAL.labels(
                model=model_label, feature=feature_label
            ).inc(cost_usd)
    except Exception as exc:
        logger.debug("Failed to record LLM metric: %s", type(exc).__name__)


def record_rag_retrieval(
    *,
    status: str,
    duration_seconds: float,
    source_count: int,
    top_score: float | None = None,
) -> None:
    """Record RAG retrieval status, latency, chunk count, and top cosine score fail-safely."""
    try:
        RAG_RETRIEVAL_REQUESTS_TOTAL.labels(status=(status or "unknown")[:48]).inc()
        RAG_RETRIEVAL_DURATION_SECONDS.observe(max(0.0, float(duration_seconds)))
        RAG_SOURCES_RETURNED.observe(max(0, int(source_count)))
        if top_score is not None:
            RAG_TOP_SCORE.observe(max(0.0, min(1.0, float(top_score))))
    except Exception as exc:
        logger.debug("Failed to record RAG retrieval metric: %s", type(exc).__name__)


def record_rag_embedding(duration_seconds: float) -> None:
    """Record embedding batch latency fail-safely."""
    try:
        RAG_EMBEDDING_DURATION_SECONDS.observe(max(0.0, float(duration_seconds)))
    except Exception as exc:
        logger.debug("Failed to record RAG embedding metric: %s", type(exc).__name__)


def set_faiss_vector_count(count: int) -> None:
    """Update the FAISS vector count gauge fail-safely."""
    try:
        RAG_FAISS_VECTORS.set(max(0, int(count)))
    except Exception as exc:
        logger.debug("Failed to update FAISS vector count gauge: %s", type(exc).__name__)


def set_stored_vector_count(count: int) -> None:
    """Update the MongoDB-persisted vector count gauge fail-safely."""
    try:
        RAG_STORED_VECTORS.set(max(0, int(count)))
    except Exception as exc:
        logger.debug("Failed to update stored vector count gauge: %s", type(exc).__name__)


def verify_metrics_bearer_token(authorization_header: str | None, expected_token: str) -> bool:
    """Constant-time validation of ``Authorization: Bearer <METRICS_TOKEN>``."""
    expected = expected_token.strip()
    if not expected or not authorization_header:
        return False
    parts = authorization_header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    provided = parts[1].strip()
    if not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def render_metrics() -> tuple[bytes, str]:
    """Serialize all registered Prometheus metrics in exposition format."""
    return generate_latest(METRICS_REGISTRY), CONTENT_TYPE_LATEST
