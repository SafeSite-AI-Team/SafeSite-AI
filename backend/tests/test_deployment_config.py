"""Unit tests for Phase 2 production deployment configuration and hardening."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="wildcard"):
        Settings(_env_file=None, app_env="production", debug=False, cors_origins="*")


def test_production_rejects_short_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="32 characters"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            cors_origins="https://app.example.com",
            jwt_secret_key="too-short-secret-123",
        )


def test_production_rejects_invalid_fernet_key() -> None:
    with pytest.raises(ValidationError, match="Fernet"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            cors_origins="https://app.example.com",
            jwt_secret_key="a" * 48,
            camera_encryption_key="not-a-valid-fernet-key",
        )


def test_production_hides_openapi_docs_and_restricts_cors() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        mongodb_uri="",
        cors_origins="https://safesite.example.com",
        jwt_secret_key="x" * 48,
        camera_encryption_key=Fernet.generate_key().decode(),
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/").json()["docs_url"] is None
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404

        ok_preflight = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "https://safesite.example.com",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,authorization",
            },
        )
        assert ok_preflight.status_code == 200
        assert (
            ok_preflight.headers["access-control-allow-origin"] == "https://safesite.example.com"
        )
        assert ok_preflight.headers["access-control-allow-credentials"] == "true"
        assert "*" not in ok_preflight.headers["access-control-allow-methods"]
        assert "*" not in ok_preflight.headers["access-control-allow-headers"]

        bad_preflight = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert bad_preflight.status_code == 400
        assert "access-control-allow-origin" not in bad_preflight.headers


def test_vercel_and_render_config_files_valid() -> None:
    vercel_path = REPO_ROOT / "frontend" / "vercel.json"
    assert vercel_path.is_file()
    vercel_cfg = json.loads(vercel_path.read_text(encoding="utf-8"))
    assert any(r["destination"] == "/index.html" for r in vercel_cfg["rewrites"])

    dockerfile_text = (REPO_ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.11-slim" in dockerfile_text
    assert "https://download.pytorch.org/whl/cpu" in dockerfile_text
    assert "--workers 1" in dockerfile_text
    assert "INSTALL_ULTRALYTICS=false" in dockerfile_text
    assert '--forwarded-allow-ips \\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\\"' in dockerfile_text
    assert "ENV KMP_DUPLICATE_LIB_OK" not in dockerfile_text

    render_yaml = (REPO_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "mountPath: /var/data/safesite_ai" in render_yaml
    assert "healthCheckPath: /api/v1/health" in render_yaml
    assert "numInstances: 1" in render_yaml
    assert "sync: false" in render_yaml
