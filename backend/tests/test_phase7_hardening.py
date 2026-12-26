"""Phase 7 hardening, camera probe, rate-limit, and graceful failure-mode tests."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.v1.ai import get_embedding_provider, get_vector_store
from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.exceptions import ServiceUnavailableError
from app.main import create_app
from app.models.enums import UserRole
from app.rag.embeddings import EmbeddingUnavailableError
from app.rag.vector_store import FAISSVectorStore
from app.services.user_service import create_user_document
from app.workers.clients import WorkerClientError
from tests.fake_mongo import FakeDatabase


class FailingEmbedder:
    model_name = "failing-embedder"

    def embed_texts(self, texts: list[str]) -> Any:
        raise EmbeddingUnavailableError("Embedding worker unavailable: simulated outage")


class FailingVisionWorker:
    def process_video(self, **kwargs: Any) -> dict[str, Any]:
        raise WorkerClientError("worker_unavailable", "Simulated vision worker outage")


@pytest.fixture
def hardened_env(tmp_path: Path) -> Generator[dict[str, Any], None, None]:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        log_level="WARNING",
        jwt_secret_key=SecretStr("super-secret-jwt-key-for-phase7-tests-1234"),
        camera_encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
        auth_rate_limit_enabled=True,
        auth_rate_limit_max_requests=3,
        auth_rate_limit_window_seconds=60,
        camera_probe_timeout_seconds=0.5,
        groq_api_key=SecretStr(""),
        groq_model="",
        yolo_model_path="",
        storage_dir=tmp_path / "storage",
        upload_dir=tmp_path / "storage" / "uploads",
        evidence_dir=tmp_path / "storage" / "evidence",
        reports_dir=tmp_path / "storage" / "reports",
        documents_dir=tmp_path / "storage" / "documents",
        faiss_dir=tmp_path / "storage" / "faiss",
        models_dir=tmp_path / "storage" / "models",
        faiss_index_path=tmp_path / "storage" / "faiss" / "index.faiss",
    )
    fake_db = FakeDatabase()
    create_user_document(
        fake_db,
        email="admin@p7.example",
        full_name="P7 Admin",
        password="AdminPassword1!",
        role=UserRole.ADMIN,
    )
    application = create_app(settings=settings)
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_database] = lambda: fake_db

    with TestClient(application) as client:
        yield {
            "app": application,
            "client": client,
            "db": fake_db,
            "settings": settings,
        }
    application.dependency_overrides.clear()


def test_security_headers_and_correlation_id(hardened_env: dict[str, Any]) -> None:
    client = hardened_env["client"]
    resp = client.get("/api/v1/health", headers={"X-Request-ID": "p7-corr-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "p7-corr-123"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert resp.headers["Cache-Control"] == "no-store"


def test_auth_rate_limiting_returns_429(hardened_env: dict[str, Any]) -> None:
    client = hardened_env["client"]
    for _ in range(3):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@p7.example", "password": "wrong-password"},
        )
        assert r.status_code == 401
    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@p7.example", "password": "wrong-password"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limit_exceeded"
    assert int(blocked.headers["Retry-After"]) >= 1
    assert blocked.headers["X-Content-Type-Options"] == "nosniff"


def test_camera_probe_safe_diagnostics_and_no_secret_leak(hardened_env: dict[str, Any]) -> None:
    client = hardened_env["client"]
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@p7.example", "password": "AdminPassword1!"},
    ).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}

    # 1. VIDEO_FILE camera -> unsupported_type
    client.post(
        "/api/v1/cameras",
        headers=h,
        json={
            "camera_id": "CAM-FILE",
            "camera_name": "File Cam",
            "location": "Lab",
            "camera_type": "VIDEO_FILE",
        },
    )
    p1 = client.post("/api/v1/cameras/CAM-FILE/probe", headers=h)
    assert p1.status_code == 200
    assert p1.json()["probe_status"] == "unsupported_type"
    assert p1.json()["reachable"] is False

    # 2. RTSP with no URL -> no_stream_url
    client.post(
        "/api/v1/cameras",
        headers=h,
        json={
            "camera_id": "CAM-NOURL",
            "camera_name": "No URL Cam",
            "location": "Lab",
            "camera_type": "RTSP",
        },
    )
    p2 = client.post("/api/v1/cameras/CAM-NOURL/probe", headers=h)
    assert p2.status_code == 200
    assert p2.json()["probe_status"] == "no_stream_url"

    # 3. file:// URL rejected safely by probe
    client.post(
        "/api/v1/cameras",
        headers=h,
        json={
            "camera_id": "CAM-LOCAL",
            "camera_name": "Local Scheme",
            "location": "Lab",
            "camera_type": "HTTP",
            "stream_url": "file:///etc/passwd",
        },
    )
    p3 = client.post("/api/v1/cameras/CAM-LOCAL/probe", headers=h)
    assert p3.status_code == 200
    assert p3.json()["probe_status"] == "unsupported_scheme"
    assert p3.json()["reachable"] is False

    # 4. RTSP with credentials on unreachable port -> never leaks password, reports unverified auth
    client.post(
        "/api/v1/cameras",
        headers=h,
        json={
            "camera_id": "CAM-RTSP",
            "camera_name": "Gate RTSP",
            "location": "Gate",
            "camera_type": "RTSP",
            "stream_url": "rtsp://camuser:SuperSecretCamPass@127.0.0.1:1/live",
        },
    )
    p4 = client.post("/api/v1/cameras/CAM-RTSP/probe", headers=h)
    assert p4.status_code == 200
    body = p4.json()
    assert body["probe_status"] == "unreachable"
    assert body["reachable"] is False
    assert body["stream_auth_verified"] is False
    assert body["video_frames_verified"] is False
    assert "SuperSecretCamPass" not in str(body)
    assert "camuser" not in str(body)


def test_graceful_failure_modes_groq_db_and_embedding_worker(
    hardened_env: dict[str, Any],
    tmp_path: Path,
) -> None:
    app = hardened_env["app"]
    client = hardened_env["client"]
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@p7.example", "password": "AdminPassword1!"},
    ).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}

    # 1. Groq unconfigured -> honest 503
    chat_res = client.post("/api/v1/ai/chat", headers=h, json={"question": "Helmet rule?"})
    assert chat_res.status_code == 503

    # 2. Embedding worker outage on document upload -> EXTRACTED_ONLY (no fake vectors!)
    app.dependency_overrides[get_embedding_provider] = lambda: FailingEmbedder()
    app.dependency_overrides[get_vector_store] = lambda: FAISSVectorStore(
        tmp_path / "isolated_faiss" / "index.faiss"
    )
    up = client.post(
        "/api/v1/documents/upload",
        headers=h,
        files={"file": ("manual.txt", b"Always wear hard hats in lift zones.", "text/plain")},
        data={"title": "Lift Safety", "access_scope": "ALL_AUTHENTICATED"},
    )
    assert up.status_code == 201
    doc = up.json()
    assert doc["status"] == "EXTRACTED_ONLY"
    assert doc["indexed_chunk_count"] == 0
    assert "unavailable" in (doc["error_message"] or "").lower()

    # 3. Corrupted FAISS index -> KB status reports consistent_with_db=False
    bad_idx = tmp_path / "corrupt_faiss" / "index.faiss"
    bad_idx.parent.mkdir(parents=True, exist_ok=True)
    bad_idx.write_bytes(b"corrupt")
    app.dependency_overrides[get_vector_store] = lambda: FAISSVectorStore(bad_idx)
    kb = client.get("/api/v1/documents/knowledge-base/status", headers=h)
    assert kb.status_code == 200
    assert kb.json()["consistent_with_db"] is False

    # 4. MongoDB unavailable -> 503 envelope (never 500)
    def _boom_db() -> Any:
        raise ServiceUnavailableError(message="Database is unavailable.")

    app.dependency_overrides[get_database] = _boom_db
    db_err = client.get("/api/v1/cameras", headers=h)
    assert db_err.status_code == 503
    assert db_err.json()["error"]["code"] == "service_unavailable"

    # 5. Vision worker outage sets video status FAILED and returns honest 503
    from app.schemas.video import VideoProcessRequest  # noqa: PLC0415
    from app.services import video_service  # noqa: PLC0415
    from app.utils import utc_now  # noqa: PLC0415

    stub_weights = tmp_path / "stub.pt"
    stub_weights.write_bytes(b"weights")
    hardened_env["settings"].yolo_model_path = str(stub_weights)
    fake_db = hardened_env["db"]
    fake_vid_path = hardened_env["settings"].upload_dir / "vid_outage.mp4"
    fake_vid_path.parent.mkdir(parents=True, exist_ok=True)
    fake_vid_path.write_bytes(b"mp4")
    fake_db["cameras"].insert_one(
        {
            "camera_id": "CAM-OUTAGE",
            "camera_name": "Outage Cam",
            "location": "Test",
            "camera_type": "VIDEO_FILE",
            "status": "UNKNOWN",
            "assigned_supervisor_ids": [],
            "created_at": utc_now(),
            "updated_at": utc_now(),
        }
    )
    fake_db["videos"].insert_one(
        {
            "video_id": "vid_outage",
            "camera_id": "CAM-OUTAGE",
            "stored_filename": "vid_outage.mp4",
            "status": "UPLOADED",
            "created_at": utc_now(),
            "updated_at": utc_now(),
        }
    )
    with pytest.raises(ServiceUnavailableError, match="unavailable"):
        video_service.process_video(
            fake_db,
            video_id="vid_outage",
            options=VideoProcessRequest(),
            current_user={"_id": "u1", "role": "ADMIN"},
            settings=hardened_env["settings"],
            vision_worker=FailingVisionWorker(),  # type: ignore[arg-type]
        )
    assert fake_db["videos"].find_one({"video_id": "vid_outage"})["status"] == "FAILED"
