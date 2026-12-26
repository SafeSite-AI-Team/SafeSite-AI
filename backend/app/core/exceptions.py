"""Custom application exceptions and centralized FastAPI error handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_ctx
from app.core.metrics import record_app_exception

logger = logging.getLogger(__name__)


class AppException(Exception):
    """Base structured exception for SafeSite AI domain and service errors."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        error_code: str = "internal_error",
        detail: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.detail = detail
        self.headers = headers


class BadRequestError(AppException):
    """Raised when a request is syntactically valid but violates domain rules."""

    def __init__(self, message: str = "Bad request.", detail: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="bad_request",
            detail=detail,
        )


class UnauthorizedError(AppException):
    """Raised when authentication is missing, invalid, expired, or revoked."""

    def __init__(
        self,
        message: str = "Authentication required.",
        error_code: str = "unauthorized",
        detail: Any = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code=error_code,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )


class ForbiddenError(AppException):
    """Raised when an authenticated user lacks permission for an action."""

    def __init__(self, message: str = "Insufficient permissions.", detail: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="forbidden",
            detail=detail,
        )


class NotFoundError(AppException):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str = "Resource not found.", detail: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="not_found",
            detail=detail,
        )


class ConflictError(AppException):
    """Raised on duplicate unique fields or conflicting state changes."""

    def __init__(self, message: str = "Resource conflict.", detail: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            error_code="conflict",
            detail=detail,
        )


class ServiceUnavailableError(AppException):
    """Raised when a required external dependency (e.g. MongoDB) is unavailable."""

    def __init__(self, message: str = "Service unavailable.", detail: Any = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="service_unavailable",
            detail=detail,
        )


def _error_payload(
    *,
    error_code: str,
    message: str,
    detail: Any = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "error": {
            "code": error_code,
            "message": message,
            "request_id": request_id_ctx.get(),
        }
    }
    if detail is not None:
        payload["error"]["detail"] = detail
    return payload


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent JSON exception handlers to the FastAPI instance."""

    @app.exception_handler(AppException)
    async def handle_app_exception(_: Request, exc: AppException) -> JSONResponse:
        record_app_exception(exc.error_code, exc.status_code)
        logger.warning(
            "Handled application exception.",
            extra={"error_code": exc.error_code, "status_code": exc.status_code},
        )
        return JSONResponse(
            status_code=exc.status_code,
            headers=exc.headers,
            content=_error_payload(
                error_code=exc.error_code,
                message=exc.message,
                detail=exc.detail,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        record_app_exception(f"http_{exc.status_code}", exc.status_code)
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                error_code=f"http_{exc.status_code}",
                message=str(exc.detail),
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        record_app_exception("validation_error", status.HTTP_422_UNPROCESSABLE_CONTENT)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_payload(
                error_code="validation_error",
                message="Request validation failed.",
                detail=jsonable_encoder(exc.errors()),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        record_app_exception("internal_server_error", status.HTTP_500_INTERNAL_SERVER_ERROR)
        logger.exception(
            "Unhandled server exception.",
            extra={"path": request.url.path, "method": request.method},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                error_code="internal_server_error",
                message="An unexpected internal error occurred.",
            ),
        )
