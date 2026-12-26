"""Shared pytest fixtures for SafeSite AI backend tests."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.v1.health import get_db_manager
from app.core.config import Settings, get_settings
from app.core.database import MongoDBManager
from app.main import create_app
from app.vision.video_reader import configure_ffmpeg_logging

configure_ffmpeg_logging()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Isolated settings pointing storage to a temporary directory with no real secrets."""
    return Settings(
        _env_file=None,
        app_name="SafeSite AI Test",
        app_version="0.1.0",
        app_env="testing",
        debug=True,
        log_level="WARNING",
        log_format="json",
        cors_origins=["http://localhost:5173"],
        mongodb_uri="",
        mongodb_db_name="safesite_ai_test",
        storage_dir=tmp_path / "storage",
        upload_dir=tmp_path / "storage" / "uploads",
        evidence_dir=tmp_path / "storage" / "evidence",
        reports_dir=tmp_path / "storage" / "reports",
        faiss_dir=tmp_path / "storage" / "faiss",
    )


@pytest.fixture
def test_db_manager(test_settings: Settings) -> MongoDBManager:
    """Unconfigured MongoDB manager isolated from any local .env file."""
    return MongoDBManager(settings=test_settings)


@pytest.fixture
def client(
    test_settings: Settings,
    test_db_manager: MongoDBManager,
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient with isolated settings and database manager overrides."""
    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    application.dependency_overrides[get_db_manager] = lambda: test_db_manager

    with TestClient(application) as test_client:
        yield test_client

    application.dependency_overrides.clear()
