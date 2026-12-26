"""Tests for Pydantic Settings configuration loading and validation."""

from __future__ import annotations

from pathlib import Path

from app.core.config import BACKEND_ROOT, Settings


def test_cors_origins_parses_comma_separated_string() -> None:
    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:5173, https://app.safesite.local ",
    )
    assert settings.cors_origins == ["http://localhost:5173", "https://app.safesite.local"]
    assert settings.cors_allow_credentials is True


def test_cors_origins_parses_json_array_string() -> None:
    settings = Settings(
        _env_file=None,
        cors_origins='["http://localhost:3000", "http://localhost:5173"]',
    )
    assert settings.cors_origins == ["http://localhost:3000", "http://localhost:5173"]


def test_cors_wildcard_disables_credentials() -> None:
    settings = Settings(_env_file=None, cors_origins="*")
    assert settings.cors_origins == ["*"]
    assert settings.cors_allow_credentials is False


def test_secrets_are_masked_in_repr() -> None:
    fake_uri = "mongodb+srv://user:supersecret@cluster.example.net/?retryWrites=true"
    settings = Settings(_env_file=None, mongodb_uri=fake_uri, groq_api_key="gsk_test_secret")
    rendered = repr(settings)
    assert "supersecret" not in rendered
    assert "gsk_test_secret" not in rendered
    assert settings.mongodb_configured is True


def test_relative_storage_paths_resolve_under_backend_root() -> None:
    settings = Settings(_env_file=None, storage_dir=Path("storage"), upload_dir="storage/uploads")
    assert settings.storage_dir == (BACKEND_ROOT / "storage").resolve()
    assert settings.upload_dir == (BACKEND_ROOT / "storage" / "uploads").resolve()


def test_api_v1_prefix_is_normalized() -> None:
    settings = Settings(_env_file=None, api_v1_prefix="api/v1/")
    assert settings.api_v1_prefix == "/api/v1"


def test_database_name_and_faiss_index_path_env_aliases(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_NAME", "safesite_custom")
    monkeypatch.setenv("FAISS_INDEX_PATH", "storage/faiss/custom.faiss")
    settings = Settings(_env_file=None)
    assert settings.database_name == "safesite_custom"
    assert settings.mongodb_db_name == "safesite_custom"
    assert (
        settings.faiss_index_path == (BACKEND_ROOT / "storage" / "faiss" / "custom.faiss").resolve()
    )
