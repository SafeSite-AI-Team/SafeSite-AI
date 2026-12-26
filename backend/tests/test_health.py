"""Tests for root, health-check, OpenAPI/Swagger, CORS, and error handling."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.v1.health import get_db_manager
from app.core.config import Settings
from app.core.database import DatabaseHealthResult
from app.main import create_app


def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "SafeSite AI Test"
    assert data["status"] == "running"
    assert data["api_v1_prefix"] == "/api/v1"
    assert data["docs_url"] == "/docs"
    assert "x-request-id" in response.headers


def test_request_id_is_propagated(client: TestClient) -> None:
    response = client.get("/", headers={"X-Request-ID": "req-abc-123"})
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "req-abc-123"


def test_health_endpoint_v1_and_root_alias(client: TestClient) -> None:
    for path in ("/api/v1/health", "/health"):
        response = client.get(path)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "SafeSite AI Test"
        assert data["database_status"] == "unconfigured"
        assert all(data["storage"].values())


def test_database_health_returns_503_when_unconfigured(client: TestClient) -> None:
    response = client.get("/api/v1/health/db")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "unconfigured"
    assert data["database"] == "safesite_ai_test"
    assert "MONGODB_URI" in data["error"]


def test_database_health_returns_200_when_connected(client: TestClient) -> None:
    mock_manager = MagicMock()
    mock_manager.verify_connection.return_value = DatabaseHealthResult(
        status="connected",
        database="safesite_ai_test",
        latency_ms=12.4,
    )
    client.app.dependency_overrides[get_db_manager] = lambda: mock_manager

    response = client.get("/api/v1/health/db")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "connected"
    assert data["latency_ms"] == 12.4
    assert data["error"] is None


def test_database_health_returns_503_when_disconnected(client: TestClient) -> None:
    mock_manager = MagicMock()
    mock_manager.verify_connection.return_value = DatabaseHealthResult(
        status="disconnected",
        database="safesite_ai_test",
        error="ConnectionFailure: Cluster unreachable",
    )
    client.app.dependency_overrides[get_db_manager] = lambda: mock_manager

    response = client.get("/api/v1/health/db")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "disconnected"
    assert data["database"] == "safesite_ai_test"
    assert "ConnectionFailure" in data["error"]


def test_application_startup_and_shutdown_lifespan(test_settings: Settings) -> None:
    configured = test_settings.model_copy(
        update={"mongodb_uri": SecretStr("mongodb+srv://user:pass@cluster.example.net/")}
    )
    mock_manager = MagicMock()
    mock_manager.last_status = "connected"
    mock_manager.verify_connection.return_value = DatabaseHealthResult(
        status="connected",
        database=configured.mongodb_db_name,
        latency_ms=5.0,
    )
    mock_db = MagicMock()
    mock_manager.get_database.return_value = mock_db

    with (
        patch("app.main.get_settings", new=lambda: configured),
        patch("app.main.db_manager", mock_manager),
        patch("app.main.initialize_database") as mock_init_db,
    ):
        application = create_app(settings=configured)
        with TestClient(application) as test_client:
            resp = test_client.get("/")
            assert resp.status_code == 200
            mock_manager.verify_connection.assert_called_once()
            mock_init_db.assert_called_once_with(mock_db)
            assert configured.upload_dir.is_dir()
            assert configured.evidence_dir.is_dir()
            assert configured.reports_dir.is_dir()
            assert configured.faiss_dir.is_dir()

        mock_manager.close.assert_called_once()


def test_lifespan_skips_db_init_when_disconnected(test_settings: Settings) -> None:
    configured = test_settings.model_copy(
        update={"mongodb_uri": SecretStr("mongodb+srv://user:pass@cluster.example.net/")}
    )
    mock_manager = MagicMock()
    mock_manager.last_status = "disconnected"
    mock_manager.verify_connection.return_value = DatabaseHealthResult(
        status="disconnected",
        database=configured.mongodb_db_name,
        error="ConnectionFailure: unreachable",
    )

    with (
        patch("app.main.get_settings", new=lambda: configured),
        patch("app.main.db_manager", mock_manager),
        patch("app.main.initialize_database") as mock_init_db,
    ):
        application = create_app(settings=configured)
        with TestClient(application) as test_client:
            assert test_client.get("/api/v1/health").status_code == 200
            mock_manager.verify_connection.assert_called_once()
            mock_init_db.assert_not_called()
        mock_manager.close.assert_called_once()


def test_openapi_and_swagger_ui_available(client: TestClient) -> None:
    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    paths = schema_resp.json()["paths"]
    assert "/" in paths
    assert "/api/v1/health" in paths
    assert "/api/v1/health/db" in paths

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
    assert "Swagger UI" in docs_resp.text


def test_cors_preflight_allows_configured_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_preflight_allows_default_dev_login_origins() -> None:
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    app = create_app(Settings(_env_file=None, mongodb_uri=""))
    with TestClient(app) as local_client:
        for origin in (
            "http://127.0.0.1:5174",
            "http://localhost:5174",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ):
            resp = local_client.options(
                "/api/v1/auth/login",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type,authorization",
                },
            )
            assert resp.status_code == 200, origin
            assert resp.headers["access-control-allow-origin"] == origin
            assert resp.headers["access-control-allow-credentials"] == "true"
            assert "POST" in resp.headers["access-control-allow-methods"]
            assert "content-type" in resp.headers["access-control-allow-headers"].lower()


def test_not_found_returns_structured_error(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    data = response.json()
    assert data["error"]["code"] == "http_404"
    assert "request_id" in data["error"]
