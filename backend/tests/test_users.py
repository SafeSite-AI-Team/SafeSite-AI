"""Tests for RBAC and user management API endpoints."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pymongo.errors import ConnectionFailure

from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.main import create_app
from app.models.enums import UserRole
from app.services.user_service import create_user_document
from tests.fake_mongo import FakeDatabase


@pytest.fixture
def rbac_env(tmp_path: Path) -> Generator[dict, None, None]:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        log_level="WARNING",
        jwt_secret_key=SecretStr("super-secret-jwt-key-for-rbac-tests-12345"),
        camera_encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
        storage_dir=tmp_path / "storage",
        upload_dir=tmp_path / "storage" / "uploads",
        evidence_dir=tmp_path / "storage" / "evidence",
        reports_dir=tmp_path / "storage" / "reports",
        faiss_dir=tmp_path / "storage" / "faiss",
    )
    fake_db = FakeDatabase()
    admin_doc = create_user_document(
        fake_db,
        email="admin@site.com",
        full_name="Site Admin",
        password="AdminPassword1!",
        role=UserRole.ADMIN,
    )
    sup_doc = create_user_document(
        fake_db,
        email="sup@site.com",
        full_name="Site Supervisor",
        password="SupPassword1!",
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
        sup_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "sup@site.com", "password": "SupPassword1!"},
        ).json()["access_token"]
        yield {
            "client": client,
            "db": fake_db,
            "admin_headers": {"Authorization": f"Bearer {admin_tok}"},
            "sup_headers": {"Authorization": f"Bearer {sup_tok}"},
            "admin_id": str(admin_doc["_id"]),
            "sup_id": str(sup_doc["_id"]),
        }

    application.dependency_overrides.clear()


def test_supervisor_cannot_access_admin_user_endpoints(rbac_env: dict) -> None:
    client = rbac_env["client"]
    sup_h = rbac_env["sup_headers"]
    sup_id = rbac_env["sup_id"]

    assert client.get("/api/v1/users", headers=sup_h).status_code == 403
    assert (
        client.post(
            "/api/v1/users/supervisors",
            headers=sup_h,
            json={"email": "new@site.com", "full_name": "New Sup", "password": "Password123!"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/users/{sup_id}/role",
            headers=sup_h,
            json={"role": "ADMIN"},
        ).status_code
        == 403
    )


def test_profile_self_update_prevents_role_escalation(rbac_env: dict) -> None:
    client = rbac_env["client"]
    sup_h = rbac_env["sup_headers"]

    ok = client.patch(
        "/api/v1/users/me",
        headers=sup_h,
        json={"full_name": "Updated Supervisor", "department": "Zone A"},
    )
    assert ok.status_code == 200
    assert ok.json()["full_name"] == "Updated Supervisor"
    assert ok.json()["role"] == "SUPERVISOR"

    forbidden_field = client.patch(
        "/api/v1/users/me",
        headers=sup_h,
        json={"role": "ADMIN"},
    )
    assert forbidden_field.status_code == 422


def test_admin_user_crud_and_safety_guards(rbac_env: dict) -> None:
    client = rbac_env["client"]
    admin_h = rbac_env["admin_headers"]
    admin_id = rbac_env["admin_id"]

    # Create supervisor
    created = client.post(
        "/api/v1/users/supervisors",
        headers=admin_h,
        json={
            "email": "sup2@site.com",
            "full_name": "Supervisor Two",
            "password": "Password123!",
            "phone": "+1-555-0100",
        },
    )
    assert created.status_code == 201
    sup2_id = created.json()["id"]

    # Duplicate supervisor email rejected
    dup = client.post(
        "/api/v1/users/supervisors",
        headers=admin_h,
        json={"email": "sup2@site.com", "full_name": "Dup", "password": "Password123!"},
    )
    assert dup.status_code == 409

    # Paginated list
    listing = client.get("/api/v1/users?page=1&page_size=2", headers=admin_h)
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["pages"] == 2

    # Get by ID + Update + Role change
    assert client.get(f"/api/v1/users/{sup2_id}", headers=admin_h).status_code == 200
    assert (
        client.patch(
            f"/api/v1/users/{sup2_id}",
            headers=admin_h,
            json={"department": "Crane Ops"},
        ).json()["department"]
        == "Crane Ops"
    )
    promoted = client.patch(
        f"/api/v1/users/{sup2_id}/role",
        headers=admin_h,
        json={"role": "ADMIN"},
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "ADMIN"

    # Admin cannot self-demote or self-deactivate
    assert (
        client.patch(
            f"/api/v1/users/{admin_id}/role",
            headers=admin_h,
            json={"role": "SUPERVISOR"},
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/v1/users/{admin_id}/status",
            headers=admin_h,
            json={"is_active": False},
        ).status_code
        == 400
    )

    # Deactivate and verify deactivated user cannot login
    deact = client.delete(f"/api/v1/users/{sup2_id}", headers=admin_h)
    assert deact.status_code == 200
    login_deact = client.post(
        "/api/v1/auth/login",
        json={"email": "sup2@site.com", "password": "Password123!"},
    )
    assert login_deact.status_code == 401

    # Hard delete
    deleted = client.delete(f"/api/v1/users/{sup2_id}?hard_delete=true", headers=admin_h)
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/users/{sup2_id}", headers=admin_h).status_code == 404


def test_database_error_returns_503(rbac_env: dict) -> None:
    client = rbac_env["client"]
    admin_h = rbac_env["admin_headers"]
    fake_db = rbac_env["db"]

    fake_db["users"].fail_with = ConnectionFailure("simulated outage")
    try:
        resp = client.get("/api/v1/users", headers=admin_h)
        assert resp.status_code == 503
    finally:
        fake_db["users"].fail_with = None
