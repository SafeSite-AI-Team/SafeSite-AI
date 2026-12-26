"""Tests for MongoDBManager connection handling and verification."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError
from pymongo.errors import ConnectionFailure

from app.core.config import Settings
from app.core.database import MongoDBManager, sanitize_error_message


def test_unconfigured_mongodb_reports_unconfigured() -> None:
    settings = Settings(_env_file=None, mongodb_uri="", mongodb_db_name="safesite_test")
    manager = MongoDBManager(settings=settings)

    result = manager.verify_connection()

    assert result.status == "unconfigured"
    assert result.database == "safesite_test"
    assert result.latency_ms is None
    assert manager.is_connected is False


def test_unconfigured_get_database_raises_runtime_error() -> None:
    settings = Settings(_env_file=None, mongodb_uri="")
    manager = MongoDBManager(settings=settings)

    with pytest.raises(RuntimeError, match="not configured"):
        manager.get_database()


def test_verify_connection_succeeds_with_ping() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri="mongodb+srv://user:pass@cluster.example.net/",
        mongodb_db_name="safesite_test",
    )
    mock_client = MagicMock()
    mock_client.admin.command.return_value = {"ok": 1}

    with patch("app.core.database.MongoClient", return_value=mock_client) as mock_ctor:
        manager = MongoDBManager(settings=settings)
        result = manager.verify_connection()

        mock_ctor.assert_called_once()
        mock_client.admin.command.assert_called_once_with("ping")
        assert result.status == "connected"
        assert result.database == "safesite_test"
        assert result.latency_ms is not None
        assert result.latency_ms >= 0
        assert manager.is_connected is True

        manager.close()
        mock_client.close.assert_called_once()
        assert manager.is_connected is False


def test_verify_connection_handles_pymongo_failure_gracefully() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri="mongodb+srv://user:pass@cluster.example.net/",
        mongodb_db_name="safesite_test",
    )
    mock_client = MagicMock()
    mock_client.admin.command.side_effect = ConnectionFailure("Cluster unreachable")

    with patch("app.core.database.MongoClient", return_value=mock_client):
        manager = MongoDBManager(settings=settings)
        result = manager.verify_connection()

        assert result.status == "disconnected"
        assert result.error is not None
        assert "ConnectionFailure" in result.error
        assert manager.is_connected is False


def test_client_uses_pooling_settings_and_reuses_single_client() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri="mongodb+srv://user:pass@cluster.example.net/",
        mongodb_db_name="safesite_ai",
        mongodb_max_pool_size=40,
        mongodb_min_pool_size=4,
        mongodb_max_idle_time_ms=30000,
        mongodb_server_selection_timeout_ms=4000,
        mongodb_connect_timeout_ms=3000,
        mongodb_socket_timeout_ms=8000,
    )
    mock_client = MagicMock()

    with patch("app.core.database.MongoClient", return_value=mock_client) as mock_ctor:
        manager = MongoDBManager(settings=settings)
        first = manager.connect()
        second = manager.connect()

        assert first is second
        mock_ctor.assert_called_once()
        _, kwargs = mock_ctor.call_args
        assert kwargs["maxPoolSize"] == 40
        assert kwargs["minPoolSize"] == 4
        assert kwargs["maxIdleTimeMS"] == 30000
        assert kwargs["serverSelectionTimeoutMS"] == 4000
        assert kwargs["connectTimeoutMS"] == 3000
        assert kwargs["socketTimeoutMS"] == 8000
        assert kwargs["retryWrites"] is True
        assert kwargs["tz_aware"] is True

        # Calling close twice is safe and closes client once.
        manager.close()
        manager.close()
        mock_client.close.assert_called_once()


def test_error_sanitization_redacts_uri_and_password() -> None:
    uri = "mongodb+srv://admin:TopSecretPass123@cluster.example.net/safesite_ai"
    raw = f"Failed connecting to {uri} with password TopSecretPass123"
    cleaned = sanitize_error_message(raw, uri)
    assert "TopSecretPass123" not in cleaned
    assert "mongodb+srv://" not in cleaned
    assert "[REDACTED_MONGODB_URI]" in cleaned


def test_verify_connection_redacts_credentials_in_error() -> None:
    uri = "mongodb+srv://admin:SecretPass999@cluster.example.net/"
    settings = Settings(_env_file=None, mongodb_uri=uri, mongodb_db_name="safesite_ai")
    mock_client = MagicMock()
    mock_client.admin.command.side_effect = ConnectionFailure(f"Auth failed for {uri}")

    with patch("app.core.database.MongoClient", return_value=mock_client):
        manager = MongoDBManager(settings=settings)
        result = manager.verify_connection()

        assert result.status == "disconnected"
        assert result.error is not None
        assert "SecretPass999" not in result.error
        assert "mongodb+srv://" not in result.error


def test_get_database_returns_target_database() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri="mongodb+srv://user:pass@cluster.example.net/",
        mongodb_db_name="safesite_ai",
    )
    mock_client = MagicMock()
    fake_db = MagicMock()
    mock_client.__getitem__.return_value = fake_db

    with patch("app.core.database.MongoClient", return_value=mock_client):
        manager = MongoDBManager(settings=settings)
        db = manager.get_database()
        assert db is fake_db
        mock_client.__getitem__.assert_called_once_with("safesite_ai")


def test_invalid_mongodb_uri_scheme_is_rejected_without_leaking_value() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, mongodb_uri="http://user:supersecret@bad-host/")
    assert "supersecret" not in str(exc_info.value)


def test_invalid_pool_bounds_are_rejected() -> None:
    with pytest.raises(ValidationError, match="MONGODB_MIN_POOL_SIZE"):
        Settings(_env_file=None, mongodb_min_pool_size=20, mongodb_max_pool_size=10)
