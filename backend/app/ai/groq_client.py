"""Reusable Groq Cloud LLM client with timeouts, retries, and secret-safe errors.

Design principles:
- Never hardcode or log API keys or full user/document prompts.
- Keep LLM inference behind the ``LLMProvider`` protocol so tests mock cleanly.
- Fail truthfully with clear errors when unconfigured, rate-limited, or unreachable.
"""

from __future__ import annotations

import importlib.util
import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import Settings
from app.core.metrics import llm_feature_ctx, record_llm_call

logger = logging.getLogger(__name__)


class LLMNotConfiguredError(RuntimeError):
    """Raised when GROQ_API_KEY or GROQ_MODEL is missing."""


class LLMUnavailableError(RuntimeError):
    """Raised when the Groq SDK is missing or the API cannot be reached."""


class LLMRateLimitError(RuntimeError):
    """Raised when Groq rate limits persist after configured retries."""


@dataclass(frozen=True, slots=True)
class LLMResult:
    """Structured completion returned by an ``LLMProvider``."""

    content: str
    model: str
    latency_ms: float
    usage: dict[str, int] | None = None


class LLMProvider(Protocol):
    """Protocol implemented by ``GroqService`` and mocked test doubles."""

    @property
    def is_configured(self) -> bool: ...

    @property
    def model_name(self) -> str: ...

    def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_completion_tokens: int | None = None,
        temperature: float | None = None,
    ) -> LLMResult: ...


class GroqService:
    """Centralized, lazy-initialized wrapper around the official Groq Python SDK."""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._client = client

    @property
    def is_configured(self) -> bool:
        return self._settings.groq_configured

    @property
    def model_name(self) -> str:
        return self._settings.groq_model.strip() or "unconfigured"

    def _ensure_client(self) -> Any:
        if self._client is not None:
            return self._client

        api_key = self._settings.groq_api_key.get_secret_value().strip()
        model = self._settings.groq_model.strip()
        if not api_key:
            raise LLMNotConfiguredError("GROQ_API_KEY is not configured. Set it in backend/.env.")
        if not model:
            raise LLMNotConfiguredError("GROQ_MODEL is not configured. Set it in backend/.env.")

        try:
            from groq import Groq
        except ImportError as exc:
            raise LLMUnavailableError(
                "The 'groq' Python SDK is not installed in the backend environment."
            ) from exc

        self._client = Groq(
            api_key=api_key,
            timeout=self._settings.groq_timeout_seconds,
            max_retries=0,  # Explicit controlled retries below.
        )
        return self._client

    def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_completion_tokens: int | None = None,
        temperature: float | None = None,
    ) -> LLMResult:
        """Send a chat completion request to Groq with controlled retries and safe errors."""
        if not self.is_configured and self._client is None:
            raise LLMNotConfiguredError(
                "Groq AI is not configured. Set GROQ_API_KEY and GROQ_MODEL in backend/.env."
            )
        model = self._settings.groq_model.strip()
        if not model:
            raise LLMNotConfiguredError("GROQ_MODEL is not configured in backend/.env.")

        client = self._ensure_client()
        payload_messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            *messages,
        ]
        max_tokens = (
            max_completion_tokens
            if max_completion_tokens is not None
            else self._settings.groq_max_completion_tokens
        )
        temp = temperature if temperature is not None else self._settings.groq_temperature

        max_retries = self._settings.groq_max_retries
        attempt = 0

        try:
            import groq as groq_mod
        except ImportError:
            groq_mod = None  # Allows injected mock clients without importing SDK.

        rate_limit_exc = getattr(groq_mod, "RateLimitError", ())
        timeout_exc = getattr(groq_mod, "APITimeoutError", ())
        conn_exc = getattr(groq_mod, "APIConnectionError", ())
        status_exc = getattr(groq_mod, "APIStatusError", ())
        auth_exc = getattr(groq_mod, "AuthenticationError", ())
        not_found_exc = getattr(groq_mod, "NotFoundError", ())

        while True:
            started = time.perf_counter()
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=payload_messages,
                    max_completion_tokens=max_tokens,
                    temperature=temp,
                )
                latency_s = time.perf_counter() - started
                latency_ms = round(latency_s * 1000, 2)
                choices = getattr(response, "choices", None) or []
                if not choices:
                    record_llm_call(
                        model=model,
                        status="empty_response",
                        duration_seconds=latency_s,
                    )
                    raise LLMUnavailableError("Groq API returned an empty completion response.")
                content = (getattr(choices[0].message, "content", None) or "").strip()
                if not content:
                    record_llm_call(
                        model=model,
                        status="empty_response",
                        duration_seconds=latency_s,
                    )
                    raise LLMUnavailableError("Groq API returned an empty message body.")

                raw_usage = getattr(response, "usage", None)
                usage: dict[str, int] | None = None
                if raw_usage is not None:
                    usage = {
                        "prompt_tokens": int(getattr(raw_usage, "prompt_tokens", 0) or 0),
                        "completion_tokens": int(getattr(raw_usage, "completion_tokens", 0) or 0),
                        "total_tokens": int(getattr(raw_usage, "total_tokens", 0) or 0),
                    }

                resolved_model = str(getattr(response, "model", model) or model)
                record_llm_call(
                    model=resolved_model,
                    status="success",
                    duration_seconds=latency_s,
                    usage=usage,
                    input_cost_per_1m_tokens=self._settings.llm_input_cost_per_1m_tokens,
                    output_cost_per_1m_tokens=self._settings.llm_output_cost_per_1m_tokens,
                )
                logger.info(
                    "Groq completion succeeded.",
                    extra={
                        "model": resolved_model,
                        "feature": llm_feature_ctx.get(),
                        "latency_ms": latency_ms,
                        **(usage or {}),
                    },
                )
                return LLMResult(
                    content=content,
                    model=resolved_model,
                    latency_ms=latency_ms,
                    usage=usage,
                )
            except (LLMUnavailableError, LLMNotConfiguredError):
                raise
            except Exception as exc:
                attempt_s = time.perf_counter() - started
                if auth_exc and isinstance(exc, auth_exc):
                    record_llm_call(model=model, status="auth_error", duration_seconds=attempt_s)
                    logger.error("Groq authentication failed.", extra={"model": model})
                    raise LLMUnavailableError(
                        "Groq API authentication failed. Verify GROQ_API_KEY in backend/.env."
                    ) from exc

                if not_found_exc and isinstance(exc, not_found_exc):
                    record_llm_call(
                        model=model, status="model_not_found", duration_seconds=attempt_s
                    )
                    logger.error("Groq model unavailable.", extra={"model": model})
                    raise LLMUnavailableError(
                        f"Configured Groq model '{model}' is not available."
                    ) from exc

                if rate_limit_exc and isinstance(exc, rate_limit_exc):
                    if attempt < max_retries:
                        attempt += 1
                        backoff = min(0.5 * (2 ** (attempt - 1)), 2.0)
                        logger.warning(
                            "Groq rate limit hit; retrying.",
                            extra={"attempt": attempt, "backoff_seconds": backoff},
                        )
                        time.sleep(backoff)
                        continue
                    record_llm_call(model=model, status="rate_limited", duration_seconds=attempt_s)
                    logger.error("Groq rate limit exceeded after retries.", extra={"model": model})
                    raise LLMRateLimitError(
                        "Groq API rate limit exceeded. Please retry shortly."
                    ) from exc

                if (timeout_exc and isinstance(exc, timeout_exc)) or (
                    conn_exc and isinstance(exc, conn_exc)
                ):
                    if attempt < max_retries:
                        attempt += 1
                        backoff = min(0.5 * (2 ** (attempt - 1)), 2.0)
                        logger.warning(
                            "Transient Groq connection/timeout error; retrying.",
                            extra={"attempt": attempt, "error_type": type(exc).__name__},
                        )
                        time.sleep(backoff)
                        continue
                    record_llm_call(
                        model=model, status="timeout_or_connection", duration_seconds=attempt_s
                    )
                    logger.error(
                        "Groq API request failed after retries.",
                        extra={"error_type": type(exc).__name__},
                    )
                    raise LLMUnavailableError(
                        "Groq API request timed out or failed to connect."
                    ) from exc

                if status_exc and isinstance(exc, status_exc):
                    status_code = getattr(exc, "status_code", None)
                    record_llm_call(
                        model=model, status="api_status_error", duration_seconds=attempt_s
                    )
                    logger.error(
                        "Groq API returned error status.",
                        extra={"status_code": status_code, "error_type": type(exc).__name__},
                    )
                    raise LLMUnavailableError(
                        f"Groq API returned an error (status {status_code})."
                    ) from exc

                # Avoid leaking secret-bearing exception strings verbatim.
                record_llm_call(model=model, status="unexpected_error", duration_seconds=attempt_s)
                logger.error(
                    "Unexpected Groq client failure.",
                    extra={"error_type": type(exc).__name__},
                )
                raise LLMUnavailableError(f"Groq AI service error ({type(exc).__name__}).") from exc


def inspect_groq_status(settings: Settings) -> dict[str, Any]:
    """Return truthful Groq configuration and SDK readiness without exposing secrets."""
    api_key_set = bool(settings.groq_api_key.get_secret_value().strip())
    model_set = bool(settings.groq_model.strip())
    sdk_installed = importlib.util.find_spec("groq") is not None

    if not api_key_set:
        status = "unconfigured"
        message = "GROQ_API_KEY is not set in backend/.env."
    elif not model_set:
        status = "model_missing"
        message = "GROQ_MODEL is not set in backend/.env."
    elif not sdk_installed:
        status = "dependency_missing"
        message = "The 'groq' Python SDK is not installed."
    else:
        status = "configured"
        message = "Groq SDK, API key, and model name are configured."

    return {
        "status": status,
        "configured": api_key_set and model_set and sdk_installed,
        "api_key_set": api_key_set,
        "model": settings.groq_model.strip() or None,
        "sdk_installed": sdk_installed,
        "timeout_seconds": settings.groq_timeout_seconds,
        "max_retries": settings.groq_max_retries,
        "message": message,
    }
