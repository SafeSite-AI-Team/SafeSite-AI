"""Tests for camera, safety zone, and safety rule CRUD and RBAC enforcement."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.security import decrypt_secret
from app.main import create_app
from app.models.enums import UserRole
from app.services.user_service import create_user_document
from tests.fake_mongo import FakeDatabase


@pytest.fixture
def cfg_env(tmp_path: Path) -> Generator[dict, None, None]:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        log_level="WARNING",
        jwt_secret_key=SecretStr("super-secret-jwt-key-for-config-tests-1234"),
        camera_encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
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
        yield {
            "client": client,
            "db": fake_db,
            "settings": settings,
            "admin_h": {"Authorization": f"Bearer {admin_tok}"},
            "sup1_h": {"Authorization": f"Bearer {sup1_tok}"},
            "sup2_h": {"Authorization": f"Bearer {sup2_tok}"},
            "sup1_id": str(sup1["_id"]),
            "sup2_id": str(sup2["_id"]),
        }

    application.dependency_overrides.clear()


def test_camera_crud_encryption_and_supervisor_scoping(cfg_env: dict) -> None:
    client = cfg_env["client"]
    db = cfg_env["db"]
    settings = cfg_env["settings"]
    admin_h = cfg_env["admin_h"]
    sup1_h = cfg_env["sup1_h"]
    sup2_h = cfg_env["sup2_h"]
    sup1_id = cfg_env["sup1_id"]

    # Register camera with embedded RTSP credentials
    resp = client.post(
        "/api/v1/cameras",
        headers=admin_h,
        json={
            "camera_id": "CAM-01",
            "camera_name": "North Gate",
            "location": "Main Entrance",
            "camera_type": "RTSP",
            "stream_url": "rtsp://camuser:TopSecretPass@10.0.0.5:554/h264",
            "assigned_supervisor_ids": [sup1_id],
        },
    )
    assert resp.status_code == 201
    cam = resp.json()
    assert cam["camera_id"] == "CAM-01"
    assert cam["status"] == "UNKNOWN"
    assert cam["has_stream_credentials"] is True
    assert "TopSecretPass" not in cam["stream_url"]
    assert "camuser" not in cam["stream_url"]
    assert "stream_credentials_encrypted" not in cam

    # Stored credentials are encrypted with Fernet, not plaintext
    raw_doc = db["cameras"].find_one({"camera_id": "CAM-01"})
    assert "TopSecretPass" not in str(raw_doc)
    assert decrypt_secret(raw_doc["stream_credentials_encrypted"], settings) == (
        "camuser:TopSecretPass"
    )

    # Duplicate camera ID rejected
    dup = client.post(
        "/api/v1/cameras",
        headers=admin_h,
        json={
            "camera_id": "CAM-01",
            "camera_name": "Dup Gate",
            "location": "Elsewhere",
        },
    )
    assert dup.status_code == 409

    # Supervisor 1 sees CAM-01; Supervisor 2 does not
    assert client.get("/api/v1/cameras", headers=sup1_h).json()["total"] == 1
    assert client.get("/api/v1/cameras", headers=sup2_h).json()["total"] == 0
    assert client.get("/api/v1/cameras/CAM-01", headers=sup1_h).status_code == 200
    assert client.get("/api/v1/cameras/CAM-01", headers=sup2_h).status_code == 403

    # Supervisor cannot create/update/delete cameras
    assert (
        client.patch(
            "/api/v1/cameras/CAM-01/status",
            headers=sup1_h,
            json={"status": "ONLINE"},
        ).status_code
        == 403
    )

    # Admin updates status & reassigns
    assert (
        client.patch(
            "/api/v1/cameras/CAM-01/status",
            headers=admin_h,
            json={"status": "MAINTENANCE"},
        ).json()["status"]
        == "MAINTENANCE"
    )
    assert (
        client.put(
            "/api/v1/cameras/CAM-01/supervisors",
            headers=admin_h,
            json={"supervisor_ids": [cfg_env["sup2_id"]]},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/cameras/CAM-01", headers=sup2_h).status_code == 200
    assert client.get("/api/v1/cameras/CAM-01", headers=sup1_h).status_code == 403

    # Soft delete marks INACTIVE
    assert client.delete("/api/v1/cameras/CAM-01", headers=admin_h).status_code == 200
    assert client.get("/api/v1/cameras/CAM-01", headers=admin_h).json()["status"] == "INACTIVE"


def test_zone_crud_validation_and_rbac(cfg_env: dict) -> None:
    client = cfg_env["client"]
    admin_h = cfg_env["admin_h"]
    sup1_h = cfg_env["sup1_h"]
    sup2_h = cfg_env["sup2_h"]

    client.post(
        "/api/v1/cameras",
        headers=admin_h,
        json={
            "camera_id": "CAM-Z1",
            "camera_name": "Crane View",
            "location": "Tower B",
            "assigned_supervisor_ids": [cfg_env["sup1_id"]],
        },
    )

    # Reject invalid polygon (< 3 distinct vertices)
    bad_poly = client.post(
        "/api/v1/zones",
        headers=admin_h,
        json={
            "zone_id": "ZONE-BAD",
            "zone_name": "Bad Zone",
            "camera_id": "CAM-Z1",
            "zone_type": "DANGER",
            "coordinates": [{"x": 0.1, "y": 0.1}, {"x": 0.1, "y": 0.1}, {"x": 0.5, "y": 0.5}],
        },
    )
    assert bad_poly.status_code == 422

    # Reject nonexistent camera reference
    bad_cam = client.post(
        "/api/v1/zones",
        headers=admin_h,
        json={
            "zone_id": "ZONE-NOCAM",
            "zone_name": "Orphan Zone",
            "camera_id": "CAM-MISSING",
            "zone_type": "RESTRICTED",
            "coordinates": [{"x": 0.0, "y": 0.0}, {"x": 1.0, "y": 0.0}, {"x": 1.0, "y": 1.0}],
        },
    )
    assert bad_cam.status_code == 400

    # Valid zone creation
    created = client.post(
        "/api/v1/zones",
        headers=admin_h,
        json={
            "zone_id": "ZONE-01",
            "zone_name": "Crane Swing Zone",
            "camera_id": "CAM-Z1",
            "zone_type": "MACHINERY",
            "coordinates": [
                {"x": 0.1, "y": 0.1},
                {"x": 0.9, "y": 0.1},
                {"x": 0.9, "y": 0.9},
                {"x": 0.1, "y": 0.9},
            ],
        },
    )
    assert created.status_code == 201

    # Duplicate zone_id -> 409
    dup = client.post(
        "/api/v1/zones",
        headers=admin_h,
        json={
            "zone_id": "ZONE-01",
            "zone_name": "Dup",
            "camera_id": "CAM-Z1",
            "zone_type": "SAFE",
            "coordinates": [{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 0, "y": 1}],
        },
    )
    assert dup.status_code == 409

    # Supervisor visibility scoped by camera assignment
    assert client.get("/api/v1/zones", headers=sup1_h).json()["total"] == 1
    assert client.get("/api/v1/zones", headers=sup2_h).json()["total"] == 0
    assert client.get("/api/v1/zones/ZONE-01", headers=sup2_h).status_code == 403

    # Supervisor cannot mutate zones
    assert (
        client.patch("/api/v1/zones/ZONE-01/status", headers=sup1_h, json={"enabled": False})
    ).status_code == 403

    # Admin updates & disables & deletes
    upd = client.patch(
        "/api/v1/zones/ZONE-01",
        headers=admin_h,
        json={"zone_name": "Updated Crane Zone", "zone_type": "DANGER"},
    )
    assert upd.status_code == 200
    assert upd.json()["zone_type"] == "DANGER"
    assert client.delete("/api/v1/zones/ZONE-01", headers=admin_h).status_code == 200
    assert client.get("/api/v1/zones/ZONE-01", headers=admin_h).json()["enabled"] is False
    assert (
        client.delete("/api/v1/zones/ZONE-01?hard_delete=true", headers=admin_h).status_code == 200
    )
    assert client.get("/api/v1/zones/ZONE-01", headers=admin_h).status_code == 404


def test_safety_rules_crud_and_supervisor_visibility(cfg_env: dict) -> None:
    client = cfg_env["client"]
    admin_h = cfg_env["admin_h"]
    sup1_h = cfg_env["sup1_h"]

    client.post(
        "/api/v1/cameras",
        headers=admin_h,
        json={"camera_id": "CAM-R1", "camera_name": "Site Entry", "location": "Gate A"},
    )
    client.post(
        "/api/v1/zones",
        headers=admin_h,
        json={
            "zone_id": "ZONE-R1",
            "zone_name": "Entry Zone",
            "camera_id": "CAM-R1",
            "zone_type": "RESTRICTED",
            "coordinates": [{"x": 0, "y": 0}, {"x": 100, "y": 0}, {"x": 100, "y": 100}],
        },
    )

    # Reject unknown severity
    bad_sev = client.post(
        "/api/v1/safety-rules",
        headers=admin_h,
        json={
            "rule_id": "RULE-BAD",
            "rule_name": "Bad Severity",
            "rule_type": "HELMET_COMPLIANCE",
            "severity": "EXTREME",
        },
    )
    assert bad_sev.status_code == 422

    # Create enabled and disabled rules
    r1 = client.post(
        "/api/v1/safety-rules",
        headers=admin_h,
        json={
            "rule_id": "RULE-01",
            "rule_name": "Helmet Required",
            "rule_type": "HELMET_COMPLIANCE",
            "severity": "HIGH",
            "enabled": True,
            "camera_ids": ["CAM-R1"],
            "zone_ids": ["ZONE-R1"],
        },
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/v1/safety-rules",
        headers=admin_h,
        json={
            "rule_id": "RULE-02",
            "rule_name": "Disabled Draft Rule",
            "rule_type": "CUSTOM",
            "severity": "LOW",
            "enabled": False,
        },
    )
    assert r2.status_code == 201

    # Duplicate rule_id -> 409
    dup = client.post(
        "/api/v1/safety-rules",
        headers=admin_h,
        json={"rule_id": "RULE-01", "rule_name": "Dup", "rule_type": "MISSING_PPE"},
    )
    assert dup.status_code == 409

    # Admin sees both; supervisor sees only enabled rule
    assert client.get("/api/v1/safety-rules", headers=admin_h).json()["total"] == 2
    assert client.get("/api/v1/safety-rules", headers=sup1_h).json()["total"] == 1
    assert client.get("/api/v1/safety-rules/RULE-01", headers=sup1_h).status_code == 200
    assert client.get("/api/v1/safety-rules/RULE-02", headers=sup1_h).status_code == 403

    # Supervisor cannot mutate rules
    assert (
        client.patch(
            "/api/v1/safety-rules/RULE-01/status",
            headers=sup1_h,
            json={"enabled": False},
        ).status_code
        == 403
    )

    # Admin updates & deletes
    upd = client.patch(
        "/api/v1/safety-rules/RULE-01",
        headers=admin_h,
        json={"severity": "CRITICAL"},
    )
    assert upd.status_code == 200
    assert upd.json()["severity"] == "CRITICAL"
    assert client.delete("/api/v1/safety-rules/RULE-01", headers=admin_h).status_code == 200
    assert client.get("/api/v1/safety-rules/RULE-01", headers=admin_h).json()["enabled"] is False
    assert (
        client.delete("/api/v1/safety-rules/RULE-01?hard_delete=true", headers=admin_h).status_code
        == 200
    )
    assert client.get("/api/v1/safety-rules/RULE-01", headers=admin_h).status_code == 404
