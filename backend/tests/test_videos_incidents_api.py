"""Integration tests for video upload, processing, incident APIs, and evidence downloads."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.v1.videos import get_object_detector
from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.main import create_app
from app.models.enums import UserRole
from app.services.user_service import create_user_document
from app.vision.detector import infer_model_capabilities
from app.vision.schemas import BoundingBox, DetectedObject, ModelCapabilities
from tests.fake_mongo import FakeDatabase


class FakePPEDetector:
    """Deterministic fake ObjectDetector used solely in automated tests."""

    def __init__(self, detections: list[DetectedObject], class_names: list[str]) -> None:
        self._detections = detections
        self._caps = infer_model_capabilities(class_names)

    @property
    def model_name(self) -> str:
        return "fake-ppe-test.pt"

    @property
    def capabilities(self) -> ModelCapabilities:
        return self._caps

    def detect_and_track(
        self,
        frame: Any,
        *,
        confidence: float | None = None,
        iou: float | None = None,
        enable_tracking: bool = True,
    ) -> list[DetectedObject]:
        return list(self._detections)


def _create_mp4_bytes(tmp_path: Path, *, num_frames: int = 8, fps: float = 4.0) -> bytes:
    path = tmp_path / "source.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (320, 240))
    assert writer.isOpened()
    for idx in range(num_frames):
        frame = np.full((240, 320, 3), fill_value=(idx * 25) % 255, dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return path.read_bytes()


@pytest.fixture
def cv_env(tmp_path: Path) -> Generator[dict[str, Any], None, None]:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        log_level="WARNING",
        jwt_secret_key=SecretStr("super-secret-jwt-key-for-vision-tests-1234"),
        camera_encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
        yolo_model_path="",
        video_max_upload_mb=1,
        video_frame_interval=2,
        ppe_temporal_window_frames=2,
        incident_dedup_cooldown_seconds=30.0,
        storage_dir=tmp_path / "storage",
        upload_dir=tmp_path / "storage" / "uploads",
        evidence_dir=tmp_path / "storage" / "evidence",
        reports_dir=tmp_path / "storage" / "reports",
        faiss_dir=tmp_path / "storage" / "faiss",
    )
    fake_db = FakeDatabase()
    create_user_document(
        fake_db,
        email="admin@site.com",
        full_name="Site Admin",
        password="AdminPassword1!",
        role=UserRole.ADMIN,
    )
    sup1 = create_user_document(
        fake_db,
        email="sup1@site.com",
        full_name="Supervisor One",
        password="SupPassword1!",
        role=UserRole.SUPERVISOR,
    )
    sup2 = create_user_document(
        fake_db,
        email="sup2@site.com",
        full_name="Supervisor Two",
        password="SupPassword2!",
        role=UserRole.SUPERVISOR,
    )

    application = create_app(settings=settings)
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_database] = lambda: fake_db

    with TestClient(application) as client:
        admin_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@site.com", "password": "AdminPassword1!"},
        ).json()["access_token"]
        sup1_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "sup1@site.com", "password": "SupPassword1!"},
        ).json()["access_token"]
        sup2_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "sup2@site.com", "password": "SupPassword2!"},
        ).json()["access_token"]

        admin_h = {"Authorization": f"Bearer {admin_tok}"}
        sup1_h = {"Authorization": f"Bearer {sup1_tok}"}
        sup2_h = {"Authorization": f"Bearer {sup2_tok}"}

        client.post(
            "/api/v1/cameras",
            headers=admin_h,
            json={
                "camera_id": "CAM-CV1",
                "camera_name": "West Crane",
                "location": "Tower West",
                "assigned_supervisor_ids": [str(sup1["_id"])],
            },
        )
        client.post(
            "/api/v1/zones",
            headers=admin_h,
            json={
                "zone_id": "ZONE-CV1",
                "zone_name": "Restricted Perimeter",
                "camera_id": "CAM-CV1",
                "zone_type": "RESTRICTED",
                "coordinates": [
                    {"x": 0.0, "y": 0.0},
                    {"x": 1.0, "y": 0.0},
                    {"x": 1.0, "y": 1.0},
                    {"x": 0.0, "y": 1.0},
                ],
            },
        )
        client.post(
            "/api/v1/safety-rules",
            headers=admin_h,
            json={
                "rule_id": "RULE-HELMET",
                "rule_name": "Helmet Required",
                "rule_type": "HELMET_COMPLIANCE",
                "severity": "HIGH",
                "enabled": True,
                "camera_ids": ["CAM-CV1"],
            },
        )
        client.post(
            "/api/v1/safety-rules",
            headers=admin_h,
            json={
                "rule_id": "RULE-ZONE",
                "rule_name": "No Entry Zone",
                "rule_type": "RESTRICTED_AREA_ENTRY",
                "severity": "CRITICAL",
                "enabled": True,
                "camera_ids": ["CAM-CV1"],
                "zone_ids": ["ZONE-CV1"],
            },
        )

        yield {
            "app": application,
            "client": client,
            "db": fake_db,
            "settings": settings,
            "admin_h": admin_h,
            "sup1_h": sup1_h,
            "sup2_h": sup2_h,
            "sup1_id": str(sup1["_id"]),
            "sup2_id": str(sup2["_id"]),
            "mp4_bytes": _create_mp4_bytes(tmp_path),
        }

    application.dependency_overrides.clear()


def test_model_status_endpoint_reports_unconfigured(cv_env: dict[str, Any]) -> None:
    client = cv_env["client"]
    resp = client.get("/api/v1/videos/model-status", headers=cv_env["admin_h"])
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "unconfigured"
    assert data["configured"] is False


def test_upload_validation_and_corrupt_video_rejection(cv_env: dict[str, Any]) -> None:
    client = cv_env["client"]
    admin_h = cv_env["admin_h"]

    # Bad extension
    bad_ext = client.post(
        "/api/v1/videos/upload",
        headers=admin_h,
        data={"camera_id": "CAM-CV1"},
        files={"file": ("script.exe", b"mz-bytes", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Bad content type
    bad_mime = client.post(
        "/api/v1/videos/upload",
        headers=admin_h,
        data={"camera_id": "CAM-CV1"},
        files={"file": ("clip.mp4", b"html", "text/html")},
    )
    assert bad_mime.status_code == 400

    # Corrupt video bytes
    corrupt = client.post(
        "/api/v1/videos/upload",
        headers=admin_h,
        data={"camera_id": "CAM-CV1"},
        files={"file": ("../../evil.mp4", b"not-a-real-video", "video/mp4")},
    )
    assert corrupt.status_code == 400

    # Valid upload with traversal-like original filename is sanitized safely
    ok = client.post(
        "/api/v1/videos/upload",
        headers=admin_h,
        data={"camera_id": "CAM-CV1", "description": "Synthetic clip"},
        files={"file": ("../../site_clip.mp4", cv_env["mp4_bytes"], "video/mp4")},
    )
    assert ok.status_code == 201
    video = ok.json()
    assert ".." not in video["original_filename"]
    assert "/" not in video["original_filename"]
    assert video["status"] == "UPLOADED"
    assert video["metadata"]["width"] == 320
    assert video["metadata"]["height"] == 240
    assert "stored_filename" not in video


def test_process_video_fails_truthfully_when_model_unconfigured(cv_env: dict[str, Any]) -> None:
    client = cv_env["client"]
    admin_h = cv_env["admin_h"]

    up = client.post(
        "/api/v1/videos/upload",
        headers=admin_h,
        data={"camera_id": "CAM-CV1"},
        files={"file": ("clip.mp4", cv_env["mp4_bytes"], "video/mp4")},
    )
    video_id = up.json()["video_id"]

    proc = client.post(f"/api/v1/videos/{video_id}/process", headers=admin_h)
    assert proc.status_code == 503
    assert client.get(f"/api/v1/videos/{video_id}", headers=admin_h).json()["status"] == "FAILED"


def test_full_mocked_pipeline_generates_deduped_incidents_and_protected_evidence(
    cv_env: dict[str, Any],
) -> None:
    app = cv_env["app"]
    client = cv_env["client"]
    db = cv_env["db"]
    admin_h = cv_env["admin_h"]
    sup1_h = cv_env["sup1_h"]
    sup2_h = cv_env["sup2_h"]

    fake_detector = FakePPEDetector(
        detections=[
            DetectedObject(0, "person", 0.94, BoundingBox(80, 40, 200, 220), track_id=9),
            DetectedObject(1, "no-helmet", 0.89, BoundingBox(105, 45, 175, 100)),
        ],
        class_names=["person", "helmet", "no-helmet"],
    )
    app.dependency_overrides[get_object_detector] = lambda: fake_detector

    up = client.post(
        "/api/v1/videos/upload",
        headers=sup1_h,
        data={"camera_id": "CAM-CV1"},
        files={"file": ("site.mp4", cv_env["mp4_bytes"], "video/mp4")},
    )
    assert up.status_code == 201
    video_id = up.json()["video_id"]

    # Unassigned supervisor cannot access video
    assert client.get(f"/api/v1/videos/{video_id}", headers=sup2_h).status_code == 403
    assert client.get("/api/v1/videos", headers=sup2_h).json()["total"] == 0

    proc = client.post(
        f"/api/v1/videos/{video_id}/process",
        headers=sup1_h,
        json={"frame_interval": 2, "confidence_threshold": 0.35},
    )
    assert proc.status_code == 200
    body = proc.json()
    summary = body["processing_summary"]
    assert body["video"]["status"] == "COMPLETED"
    assert summary["sampled_frames"] == 4
    # 1 MISSING_HELMET + 1 RESTRICTED_ZONE_ENTRY, deduplicated across remaining frames
    assert summary["incidents_created"] == 2
    assert summary["evidence_saved"] == 2
    assert any("vest" in w.lower() for w in summary["warnings"])

    # Incidents scoped to authorized supervisor only
    sup1_inc = client.get("/api/v1/incidents", headers=sup1_h).json()
    sup2_inc = client.get("/api/v1/incidents", headers=sup2_h).json()
    assert sup1_inc["total"] == 2
    assert sup2_inc["total"] == 0

    first_incident = sup1_inc["items"][0]
    incident_id = first_incident["incident_id"]
    evidence_id = first_incident["evidence_id"]
    assert evidence_id is not None

    # No raw binary stored in MongoDB evidence collection
    ev_doc = db["evidence"].find_one({"evidence_id": evidence_id})
    assert isinstance(ev_doc["relative_path"], str)
    assert "bytes" not in ev_doc
    assert "image" not in ev_doc

    # Evidence metadata & file download protected by RBAC
    assert (
        client.get(f"/api/v1/incidents/{incident_id}/evidence", headers=sup2_h).status_code == 403
    )
    ev_list = client.get(f"/api/v1/incidents/{incident_id}/evidence", headers=sup1_h)
    assert ev_list.status_code == 200
    assert len(ev_list.json()) == 1

    ev_file = client.get(
        f"/api/v1/incidents/{incident_id}/evidence/{evidence_id}/file",
        headers=sup1_h,
    )
    assert ev_file.status_code == 200
    assert ev_file.headers["content-type"].startswith("image/jpeg")
    assert len(ev_file.content) > 0

    assert (
        client.get(
            f"/api/v1/incidents/{incident_id}/evidence/{evidence_id}/file",
            headers=sup2_h,
        ).status_code
        == 403
    )

    # Status update workflow
    upd = client.patch(
        f"/api/v1/incidents/{incident_id}/status",
        headers=admin_h,
        json={"status": "ACKNOWLEDGED"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "ACKNOWLEDGED"
