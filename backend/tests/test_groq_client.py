"""Unit tests for GroqService using mocked SDK clients and error classes."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import groq
import httpx
import pytest
from pydantic import SecretStr

from app.ai.groq_client import (
    GroqService,
    LLMNotConfiguredError,
    LLMRateLimitError,
    LLMUnavailableError,
    inspect_groq_status,
)
from app.core.config import Settings


def _groq_settings(**overrides) -> Settings:
    defaults = dict(
        _env_file=None,
        app_env="testing",
        groq_api_key=SecretStr("gsk_test_fake_secret_value_12345"),
        groq_model="openai/gpt-oss-120b",
        groq_timeout_seconds=10.0,
        groq_max_retries=2,
        groq_max_completion_tokens=256,
        groq_temperature=0.1,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _fake_response(content: str = "Wear a certified helmet.", model: str = "openai/gpt-oss-120b"):
    return SimpleNamespace(
        model=model,
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=20, completion_tokens=8, total_tokens=28),
    )


def _make_httpx_response(status_code: int) -> httpx.Response:
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return httpx.Response(status_code=status_code, request=req)


def test_inspect_groq_status_reports_missing_key_and_configured_without_leak() -> None:
    missing = inspect_groq_status(_groq_settings(groq_api_key=SecretStr("")))
    assert missing["status"] == "unconfigured"
    assert missing["configured"] is False
    assert missing["api_key_set"] is False

    no_model = inspect_groq_status(_groq_settings(groq_model=""))
    assert no_model["status"] == "model_missing"
    assert no_model["configured"] is False

    ready = inspect_groq_status(_groq_settings())
    assert ready["status"] == "configured"
    assert ready["configured"] is True
    assert ready["model"] == "openai/gpt-oss-120b"
    assert "gsk_test_fake_secret_value_12345" not in repr(ready)


def test_groq_service_raises_when_unconfigured() -> None:
    svc = GroqService(_groq_settings(groq_api_key=SecretStr("")))
    with pytest.raises(LLMNotConfiguredError):
        svc.generate(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])


def test_groq_service_returns_structured_completion() -> None:
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _fake_response()

    svc = GroqService(_groq_settings(), client=mock_client)
    res = svc.generate(system_prompt="sys", messages=[{"role": "user", "content": "hello"}])

    assert res.content == "Wear a certified helmet."
    assert res.model == "openai/gpt-oss-120b"
    assert res.usage == {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28}
    assert res.latency_ms >= 0


def test_groq_service_retries_rate_limit_and_succeeds() -> None:
    mock_client = MagicMock()
    rate_err = groq.RateLimitError(
        message="rate limited",
        response=_make_httpx_response(429),
        body=None,
    )
    mock_client.chat.completions.create.side_effect = [rate_err, _fake_response("Recovered")]

    svc = GroqService(_groq_settings(groq_max_retries=2), client=mock_client)
    with patch("app.ai.groq_client.time.sleep"):
        res = svc.generate(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])

    assert res.content == "Recovered"
    assert mock_client.chat.completions.create.call_count == 2


def test_groq_service_raises_rate_limit_after_exhausting_retries() -> None:
    mock_client = MagicMock()
    rate_err = groq.RateLimitError(
        message="rate limited",
        response=_make_httpx_response(429),
        body=None,
    )
    mock_client.chat.completions.create.side_effect = rate_err

    svc = GroqService(_groq_settings(groq_max_retries=1), client=mock_client)
    with patch("app.ai.groq_client.time.sleep"):
        with pytest.raises(LLMRateLimitError):
            svc.generate(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])
    assert mock_client.chat.completions.create.call_count == 2


def test_groq_service_handles_auth_and_missing_model_errors_safely() -> None:
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = groq.AuthenticationError(
        message="bad key gsk_test_fake_secret_value_12345",
        response=_make_httpx_response(401),
        body=None,
    )
    svc = GroqService(_groq_settings(), client=mock_client)
    with pytest.raises(LLMUnavailableError, match="authentication failed") as exc_info:
        svc.generate(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])
    assert "gsk_test_fake_secret_value_12345" not in str(exc_info.value)

    mock_client.chat.completions.create.side_effect = groq.NotFoundError(
        message="model not found",
        response=_make_httpx_response(404),
        body=None,
    )
    with pytest.raises(LLMUnavailableError, match="not available"):
        svc.generate(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])
