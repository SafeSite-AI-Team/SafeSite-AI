"""MongoDB Atlas connection manager built on PyMongo.

Design principles:
- Never log or return raw MongoDB URIs or passwords in error messages.
- Reuse a single thread-safe PyMongo ``MongoClient`` with connection pooling.
- If ``MONGODB_URI`` is unset, report status as ``unconfigured`` truthfully so
  the API server can still boot and serve Swagger UI / liveness checks.
- Verify live connectivity with an explicit ``ping`` command.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import ConfigurationError, PyMongoError

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

DatabaseStatus = Literal["connected", "disconnected", "unconfigured"]

_MONGO_URI_PATTERN = re.compile(r"mongodb(?:\+srv)?://[^\s,'\"]+", re.IGNORECASE)


def sanitize_error_message(message: str, secret_uri: str = "") -> str:
    """Strip any MongoDB connection strings or passwords from error text."""
    sanitized = _MONGO_URI_PATTERN.sub("[REDACTED_MONGODB_URI]", message)
    if secret_uri:
        try:
            parsed = urlsplit(secret_uri)
            if parsed.password:
                sanitized = sanitized.replace(parsed.password, "[REDACTED]")
        except ValueError:
            pass
        sanitized = sanitized.replace(secret_uri, "[REDACTED_MONGODB_URI]")
    return sanitized


@dataclass(slots=True)
class DatabaseHealthResult:
    """Result returned by a live database verification check."""

    status: DatabaseStatus
    database: str
    latency_ms: float | None = None
    error: str | None = None


class MongoDBManager:
    """Manages a single pooled PyMongo client lifecycle for the FastAPI application."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings
        self._client: MongoClient | None = None
        self._lock = threading.Lock()
        self._last_status: DatabaseStatus = "unconfigured"

    @property
    def settings(self) -> Settings:
        return self._settings if self._settings is not None else get_settings()

    @property
    def is_connected(self) -> bool:
        return self._last_status == "connected" and self._client is not None

    @property
    def last_status(self) -> DatabaseStatus:
        if not self.settings.mongodb_configured:
            return "unconfigured"
        return self._last_status

    def connect(self) -> MongoClient | None:
        """Initialize (or return) the shared pooled PyMongo client.

        Returns ``None`` when ``MONGODB_URI`` is not configured.
        """
        cfg = self.settings
        uri = cfg.mongodb_uri.get_secret_value().strip()
        if not uri:
            self._last_status = "unconfigured"
            logger.warning(
                "MongoDB URI is not configured; starting without an active database connection.",
                extra={"database": cfg.mongodb_db_name},
            )
            return None

        if self._client is not None:
            return self._client

        with self._lock:
            if self._client is not None:
                return self._client

            self._client = MongoClient(
                uri,
                maxPoolSize=cfg.mongodb_max_pool_size,
                minPoolSize=cfg.mongodb_min_pool_size,
                maxIdleTimeMS=cfg.mongodb_max_idle_time_ms,
                serverSelectionTimeoutMS=cfg.mongodb_server_selection_timeout_ms,
                connectTimeoutMS=cfg.mongodb_connect_timeout_ms,
                socketTimeoutMS=cfg.mongodb_socket_timeout_ms,
                retryWrites=True,
                tz_aware=True,
                appname=cfg.app_name,
            )
            logger.info(
                "Initialized pooled MongoDB client.",
                extra={
                    "database": cfg.mongodb_db_name,
                    "max_pool_size": cfg.mongodb_max_pool_size,
                    "min_pool_size": cfg.mongodb_min_pool_size,
                    "server_selection_timeout_ms": cfg.mongodb_server_selection_timeout_ms,
                    "connect_timeout_ms": cfg.mongodb_connect_timeout_ms,
                },
            )
            return self._client

    def verify_connection(self) -> DatabaseHealthResult:
        """Run a live ``ping`` command against MongoDB Atlas and return status."""
        cfg = self.settings
        uri = cfg.mongodb_uri.get_secret_value().strip()
        if not uri:
            self._last_status = "unconfigured"
            return DatabaseHealthResult(
                status="unconfigured",
                database=cfg.mongodb_db_name,
                error="MONGODB_URI is not set. Configure it in backend/.env.",
            )

        started = time.perf_counter()
        try:
            client = self.connect()
            if client is None:
                self._last_status = "unconfigured"
                return DatabaseHealthResult(
                    status="unconfigured",
                    database=cfg.mongodb_db_name,
                    error="MONGODB_URI is not set. Configure it in backend/.env.",
                )

            client.admin.command("ping")
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self._last_status = "connected"
            logger.info(
                "MongoDB connection verified.",
                extra={"database": cfg.mongodb_db_name, "latency_ms": latency_ms},
            )
            return DatabaseHealthResult(
                status="connected",
                database=cfg.mongodb_db_name,
                latency_ms=latency_ms,
            )
        except (ConfigurationError, PyMongoError) as exc:
            self._last_status = "disconnected"
            safe_detail = sanitize_error_message(str(exc), uri)
            error_summary = f"{type(exc).__name__}: {safe_detail}"
            logger.error(
                "MongoDB connection verification failed.",
                extra={"database": cfg.mongodb_db_name, "error_type": type(exc).__name__},
            )
            return DatabaseHealthResult(
                status="disconnected",
                database=cfg.mongodb_db_name,
                error=error_summary,
            )

    def get_database(self) -> Database:
        """Return the configured PyMongo ``Database`` instance.

        Raises ``RuntimeError`` when MongoDB is unconfigured or unavailable.
        """
        cfg = self.settings
        if not cfg.mongodb_configured:
            raise RuntimeError("MongoDB is not configured. Set MONGODB_URI in backend/.env.")
        client = self.connect()
        if client is None:
            raise RuntimeError("MongoDB client is unavailable.")
        return client[cfg.mongodb_db_name]

    def close(self) -> None:
        """Close the active PyMongo client cleanly if one exists."""
        with self._lock:
            if self._client is not None:
                self._client.close()
                self._client = None
                logger.info("Closed MongoDB client connection.")
        if self.settings.mongodb_configured:
            self._last_status = "disconnected"
        else:
            self._last_status = "unconfigured"


# Module-level singleton managed by FastAPI lifespan events.
db_manager = MongoDBManager()


def get_database() -> Database:
    """FastAPI dependency returning the active MongoDB database handle.

    Raises a 503 ``ServiceUnavailableError`` when the database is unconfigured
    or unreachable, ensuring truthful error responses.
    """
    from app.core.exceptions import ServiceUnavailableError

    try:
        return db_manager.get_database()
    except (RuntimeError, ConfigurationError, PyMongoError) as exc:
        secret_uri = db_manager.settings.mongodb_uri.get_secret_value().strip()
        raise ServiceUnavailableError(
            message="Database is unavailable.",
            detail=sanitize_error_message(str(exc), secret_uri),
        ) from exc
