"""Unit and integration tests for Prometheus metrics foundation."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.ai.groq_client import GroqService
from app.core import metrics
from app.core.config import Settings
from app.main import create_app


def _metric_value(name: str, labels: dict[str, str]) -> float:
    sample = metrics.METRICS_REGISTRY.get_sample_value(name, labels)
    return float(sample) if sample is not None else 0.0


def test_metrics_disabled_when_token_missing_even_in_production() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        mongodb_uri="",
        cors_origins="https://app.example.com",
        jwt_secret_key="a" * 48,
        metrics_enabled=True,
        metrics_token="",
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        resp = client.get("/metrics")
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "metrics_disabled"


def test_metrics_disabled_flag_returns_404() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri="",
        metrics_enabled=False,
        metrics_token="test-metrics-secret-token",
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        resp = client.get("/metrics", headers={"Authorization": "Bearer test-metrics-secret-token"})
        assert resp.status_code == 404


def test_metrics_auth_enforcement_and_excluded_from_openapi() -> None:
    token = "test-metrics-secret-token-123456"
    settings = Settings(
        _env_file=None,
        mongodb_uri="",
        metrics_enabled=True,
        metrics_token=token,
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert "/metrics" not in schema["paths"]

        # Missing header -> 401
        missing = client.get("/metrics")
        assert missing.status_code == 401
        assert missing.headers["www-authenticate"] == "Bearer"

        # Wrong token -> 401
        wrong = client.get("/metrics", headers={"Authorization": "Bearer wrong-token"})
        assert wrong.status_code == 401

        # Malformed scheme -> 401
        bad_scheme = client.get("/metrics", headers={"Authorization": f"Basic {token}"})
        assert bad_scheme.status_code == 401

        # Valid Bearer token -> 200 Prometheus text format
        before_health = _metric_value(
            "safesite_http_requests_total",
            {"method": "GET", "route": "/api/v1/health", "status_code": "200"},
        )
        assert client.get("/api/v1/health").status_code == 200
        ok = client.get("/metrics", headers={"Authorization": f"Bearer {token}"})
        assert ok.status_code == 200
        assert "text/plain" in ok.headers["content-type"]
        assert "safesite_http_requests_total" in ok.text
        assert "safesite_http_request_duration_seconds" in ok.text
        assert ok.headers["cache-control"] == "no-store"
        # /metrics scrape itself must not increment safesite_http_requests_total
        assert _metric_value(
            "safesite_http_requests_total",
            {"method": "GET", "route": "/metrics", "status_code": "200"},
        ) == 0.0
        assert (
            _metric_value(
                "safesite_http_requests_total",
                {"method": "GET", "route": "/api/v1/health", "status_code": "200"},
            )
            == before_health + 1.0
        )


def test_metrics_records_normalized_routes_and_early_429() -> None:
    token = "test-metrics-429-token"
    settings = Settings(
        _env_file=None,
        mongodb_uri="",
        metrics_enabled=True,
        metrics_token=token,
        auth_rate_limit_enabled=True,
        auth_rate_limit_max_requests=1,
        auth_rate_limit_window_seconds=60,
    )
    app = create_app(settings=settings)
    before_unmatched = _metric_value(
        "safesite_http_requests_total",
        {"method": "GET", "route": metrics.UNMATCHED_ROUTE_LABEL, "status_code": "404"},
    )
    before_429 = _metric_value(
        "safesite_http_errors_total",
        {"method": "POST", "route": "/api/v1/auth/login", "status_code": "429"},
    )
    before_rl = _metric_value(
        "safesite_auth_rate_limited_total",
        {"route": "/api/v1/auth/login"},
    )
    with TestClient(app) as client:
        # Unknown path uses __unmatched__ instead of raw dynamic URL
        assert client.get("/api/v1/random-missing-id-abc123").status_code == 404
        # First login consumes the 1-request bucket; second hits early HTTP 429
        client.post("/api/v1/auth/login", json={})
        rl_resp = client.post("/api/v1/auth/login", json={})
        assert rl_resp.status_code == 429

        scrape = client.get("/metrics", headers={"Authorization": f"Bearer {token}"}).text
        assert "random-missing-id-abc123" not in scrape

    assert (
        _metric_value(
            "safesite_http_requests_total",
            {"method": "GET", "route": metrics.UNMATCHED_ROUTE_LABEL, "status_code": "404"},
        )
        == before_unmatched + 1.0
    )
    assert (
        _metric_value(
            "safesite_http_errors_total",
            {"method": "POST", "route": "/api/v1/auth/login", "status_code": "429"},
        )
        == before_429 + 1.0
    )
    assert (
        _metric_value("safesite_auth_rate_limited_total", {"route": "/api/v1/auth/login"})
        == before_rl + 1.0
    )


def test_metrics_normalizes_path_parameters_for_matched_routes() -> None:
    token = "test-metrics-param-token"
    settings = Settings(
        _env_file=None,
        mongodb_uri="",
        metrics_enabled=True,
        metrics_token=token,
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        # Hits auth dependency (401), yet FastAPI resolves matched route template.
        client.get("/api/v1/cameras/CAM-SECRET-ID-999")
        scrape = client.get("/metrics", headers={"Authorization": f"Bearer {token}"}).text
        assert "CAM-SECRET-ID-999" not in scrape
        assert 'route="/api/v1/cameras/{camera_id}"' in scrape


def test_groq_client_records_tokens_and_estimated_cost() -> None:
    model_name = "test-metrics-model"
    settings = Settings(
        _env_file=None,
        groq_api_key="gsk_test_only",
        groq_model=model_name,
        llm_input_cost_per_1m_tokens=2.0,
        llm_output_cost_per_1m_tokens=4.0,
    )
    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value = SimpleNamespace(
        model=model_name,
        choices=[SimpleNamespace(message=SimpleNamespace(content="Safety check ok."))],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50, total_tokens=150),
    )

    before_reqs = _metric_value(
        "safesite_llm_requests_total",
        {"model": model_name, "feature": "chat", "status": "success"},
    )
    before_prompt = _metric_value(
        "safesite_llm_tokens_total",
        {"model": model_name, "feature": "chat", "token_type": "prompt"},
    )
    before_cost = _metric_value(
        "safesite_llm_estimated_cost_usd_total",
        {"model": model_name, "feature": "chat"},
    )

    ctx_token = metrics.llm_feature_ctx.set("chat")
    try:
        result = GroqService(settings, client=fake_client).generate(
            system_prompt="sys", messages=[{"role": "user", "content": "hi"}]
        )
    finally:
        metrics.llm_feature_ctx.reset(ctx_token)

    assert result.content == "Safety check ok."
    assert (
        _metric_value(
            "safesite_llm_requests_total",
            {"model": model_name, "feature": "chat", "status": "success"},
        )
        == before_reqs + 1.0
    )
    assert (
        _metric_value(
            "safesite_llm_tokens_total",
            {"model": model_name, "feature": "chat", "token_type": "prompt"},
        )
        == before_prompt + 100.0
    )
    assert (
        _metric_value(
            "safesite_llm_tokens_total",
            {"model": model_name, "feature": "chat", "token_type": "completion"},
        )
        >= 50.0
    )
    expected_cost_delta = (100 / 1_000_000.0) * 2.0 + (50 / 1_000_000.0) * 4.0
    assert (
        abs(
            _metric_value(
                "safesite_llm_estimated_cost_usd_total",
                {"model": model_name, "feature": "chat"},
            )
            - (before_cost + expected_cost_delta)
        )
        < 1e-12
    )


def test_rag_metrics_and_failure_safety() -> None:
    before_ok = _metric_value("safesite_rag_retrieval_requests_total", {"status": "ok"})
    metrics.record_rag_retrieval(
        status="ok",
        duration_seconds=0.12,
        source_count=3,
        top_score=0.87,
    )
    metrics.record_rag_embedding(0.25)
    metrics.set_faiss_vector_count(42)
    metrics.set_stored_vector_count(427)
    assert _metric_value("safesite_rag_retrieval_requests_total", {"status": "ok"}) == (
        before_ok + 1.0
    )
    assert metrics.METRICS_REGISTRY.get_sample_value("safesite_rag_faiss_vectors", {}) == 42.0
    assert metrics.METRICS_REGISTRY.get_sample_value("safesite_rag_stored_vectors", {}) == 427.0

    # Internal metric failure must never propagate to callers or break HTTP requests.
    with patch.object(metrics.HTTP_REQUESTS_TOTAL, "labels", side_effect=RuntimeError("boom")):
        settings = Settings(_env_file=None, mongodb_uri="")
        app = create_app(settings=settings)
        with TestClient(app) as client:
            assert client.get("/api/v1/health").status_code == 200
        metrics.record_llm_call(model="m", status="success", usage={"total_tokens": 10})
        metrics.record_rag_retrieval(status="ok", duration_seconds=0.1, source_count=1)


def test_zero_cost_llm_call_emits_cost_series_and_grafana_files_valid() -> None:
    import json
    from pathlib import Path

    import yaml

    model_name = "zero-cost-test-model"
    metrics.record_llm_call(
        model=model_name,
        feature="chat",
        status="success",
        duration_seconds=0.5,
        usage={"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
        input_cost_per_1m_tokens=0.0,
        output_cost_per_1m_tokens=0.0,
    )
    sample = metrics.METRICS_REGISTRY.get_sample_value(
        "safesite_llm_estimated_cost_usd_total",
        {"model": model_name, "feature": "chat"},
    )
    assert sample == 0.0

    repo_root = Path(__file__).resolve().parents[2]
    dash = json.loads(
        (repo_root / "grafana" / "safesite_ai_dashboard.json").read_text(encoding="utf-8")
    )
    assert dash["title"] == "SafeSite AI Monitoring"
    assert len(dash["panels"]) == 12
    for panel in dash["panels"]:
        for target in panel["targets"]:
            assert 'job="safesite-ai-backend"' in target["expr"]

    by_id = {p["id"]: p for p in dash["panels"]}
    assert "increase(" not in by_id[10]["targets"][0]["expr"]
    assert "safesite_rag_retrieval_requests_total" in by_id[10]["targets"][0]["expr"]
    assert "Unavailable on Render Free" not in by_id[11]["title"]
    panel12_exprs = [t["expr"] for t in by_id[12]["targets"]]
    assert any("safesite_rag_stored_vectors" in e for e in panel12_exprs)
    assert any("safesite_rag_faiss_vectors" in e for e in panel12_exprs)

    alerts = yaml.safe_load(
        (repo_root / "grafana" / "safesite_ai_alerts.yaml").read_text(encoding="utf-8")
    )
    assert len(alerts["groups"][0]["rules"]) == 6
