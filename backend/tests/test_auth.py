"""Tests for authentication, JWT validation, logout revocation, and password change."""

from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.core.database import get_database
from app.core.security import create_access_token
from app.main import create_app
from app.models.enums import UserRole
from app.services.user_service import create_user_document
from tests.fake_mongo import FakeDatabase


@pytest.fixture
def auth_env(tmp_path: Path) -> Generator[tuple[TestClient, FakeDatabase, Settings], None, None]:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        log_level="WARNING",
        jwt_secret_key=SecretStr("super-secret-jwt-key-for-testing-123456"),
        jwt_algorithm="HS256",
        jwt_access_token_expire_minutes=60,
        camera_encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
        storage_dir=tmp_path / "storage",
        upload_dir=tmp_path / "storage" / "uploads",
        evidence_dir=tmp_path / "storage" / "evidence",
        reports_dir=tmp_path / "storage" / "reports",
        faiss_dir=tmp_path / "storage" / "faiss",
    )
    fake_db = FakeDatabase()
    application = create_app(settings=settings)
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_database] = lambda: fake_db

    with TestClient(application) as client:
        yield client, fake_db, settings

    application.dependency_overrides.clear()


def test_register_assigns_supervisor_and_hides_password_hash(auth_env) -> None:
    client, fake_db, _ = auth_env
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Supervisor@Site.com",
            "full_name": "Site Supervisor",
            "password": "Password123!",
            "department": "Safety",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "supervisor@site.com"
    assert data["role"] == "SUPERVISOR"
    assert data["is_active"] is True
    assert "password_hash" not in data
    assert "password" not in data

    stored = fake_db["users"].find_one({"email": "supervisor@site.com"})
    assert stored is not None
    assert stored["password_hash"] != "Password123!"


def test_register_blocks_role_privilege_escalation(auth_env) -> None:
    client, _, _ = auth_env
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@site.com",
            "full_name": "Attacker",
            "password": "Password123!",
            "role": "ADMIN",
        },
    )
    assert resp.status_code == 422


def test_duplicate_registration_returns_409(auth_env) -> None:
    client, _, _ = auth_env
    payload = {
        "email": "dup@site.com",
        "full_name": "Dup User",
        "password": "Password123!",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    assert client.post("/api/v1/auth/register", json=payload).status_code == 409


def test_login_success_and_invalid_password(auth_env) -> None:
    client, _, _ = auth_env
    client.post(
        "/api/v1/auth/register",
        json={"email": "worker@site.com", "full_name": "Lead Worker", "password": "Password123!"},
    )

    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "worker@site.com", "password": "WrongPassword!"},
    )
    assert bad.status_code == 401

    good = client.post(
        "/api/v1/auth/login",
        json={"email": "worker@site.com", "password": "Password123!"},
    )
    assert good.status_code == 200
    body = good.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "worker@site.com"
    assert "password_hash" not in body["user"]


def test_auth_me_logout_revocation_and_invalid_tokens(auth_env) -> None:
    client, fake_db, settings = auth_env
    user_doc = create_user_document(
        fake_db,
        email="alice@site.com",
        full_name="Alice Safety",
        password="Password123!",
        role=UserRole.SUPERVISOR,
    )

    # Missing token
    assert client.get("/api/v1/auth/me").status_code == 401
    # Invalid token
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code
        == 401
    )
    # Expired token
    expired = create_access_token(
        subject=str(user_doc["_id"]),
        role=UserRole.SUPERVISOR,
        settings=settings,
        expires_delta=timedelta(seconds=-10),
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired.token}"},
        ).status_code
        == 401
    )

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@site.com", "password": "Password123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    # Logout revokes token
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    revoked_resp = client.get("/api/v1/auth/me", headers=headers)
    assert revoked_resp.status_code == 401
    assert revoked_resp.json()["error"]["code"] == "token_revoked"


def test_change_password_and_login_with_new_password(auth_env) -> None:
    client, _, _ = auth_env
    client.post(
        "/api/v1/auth/register",
        json={"email": "pw@site.com", "full_name": "PW User", "password": "OldPassword1!"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "pw@site.com", "password": "OldPassword1!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    wrong_cur = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "NopePassword1!", "new_password": "NewPassword2!"},
    )
    assert wrong_cur.status_code == 401

    ok = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "OldPassword1!", "new_password": "NewPassword2!"},
    )
    assert ok.status_code == 200

    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "pw@site.com", "password": "OldPassword1!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "pw@site.com", "password": "NewPassword2!"},
        ).status_code
        == 200
    )
