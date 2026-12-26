"""Unit tests for password hashing, JWT creation/validation, and camera encryption."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError
from app.core.security import (
    create_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    parse_and_sanitize_stream_url,
    verify_password,
)
from app.models.enums import UserRole


def _security_settings(tmp_path: Path, **overrides) -> Settings:
    defaults = dict(
        _env_file=None,
        app_env="testing",
        jwt_secret_key=SecretStr("test-jwt-secret-key-at-least-32-chars!!"),
        jwt_algorithm="HS256",
        jwt_access_token_expire_minutes=30,
        camera_encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
        storage_dir=tmp_path / "storage",
        upload_dir=tmp_path / "storage" / "uploads",
        evidence_dir=tmp_path / "storage" / "evidence",
        reports_dir=tmp_path / "storage" / "reports",
        faiss_dir=tmp_path / "storage" / "faiss",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_argon2_password_hash_and_verify() -> None:
    hashed = hash_password("StrongPass!2026")
    assert hashed != "StrongPass!2026"
    assert hashed.startswith("$argon2")
    assert verify_password("StrongPass!2026", hashed) is True
    assert verify_password("WrongPass!2026", hashed) is False
    assert verify_password("", hashed) is False


def test_jwt_missing_secret_raises_503(tmp_path: Path) -> None:
    settings = _security_settings(tmp_path, jwt_secret_key=SecretStr(""))
    with pytest.raises(ServiceUnavailableError):
        create_access_token(
            subject="507f1f77bcf86cd799439011", role=UserRole.ADMIN, settings=settings
        )


def test_jwt_expired_token_rejected(tmp_path: Path) -> None:
    settings = _security_settings(tmp_path)
    from app.core.security import decode_access_token

    expired = create_access_token(
        subject="507f1f77bcf86cd799439011",
        role=UserRole.SUPERVISOR,
        settings=settings,
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(UnauthorizedError, match="expired"):
        decode_access_token(expired.token, settings)


def test_jwt_tampered_token_rejected(tmp_path: Path) -> None:
    settings = _security_settings(tmp_path)
    from app.core.security import decode_access_token

    token = create_access_token(
        subject="507f1f77bcf86cd799439011",
        role=UserRole.SUPERVISOR,
        settings=settings,
    )
    tampered = token.token[:-2] + ("AA" if token.token[-2:] != "AA" else "BB")
    with pytest.raises(UnauthorizedError, match="Invalid"):
        decode_access_token(tampered, settings)


def test_camera_secret_encryption_round_trip(tmp_path: Path) -> None:
    settings = _security_settings(tmp_path)
    raw = "cam_user:UltraSecret!123"
    ciphertext = encrypt_secret(raw, settings)
    assert raw not in ciphertext
    assert decrypt_secret(ciphertext, settings) == raw


def test_camera_encryption_requires_key(tmp_path: Path) -> None:
    settings = _security_settings(tmp_path, camera_encryption_key=SecretStr(""))
    with pytest.raises(ServiceUnavailableError):
        encrypt_secret("secret", settings)


def test_stream_url_credential_redaction() -> None:
    parsed = parse_and_sanitize_stream_url("rtsp://camuser:SuperSecret@192.168.1.25:554/stream1")
    assert parsed.has_credentials is True
    assert parsed.raw_credentials == "camuser:SuperSecret"
    assert "SuperSecret" not in parsed.sanitized_url
    assert "camuser" not in parsed.sanitized_url
    assert parsed.sanitized_url == "rtsp://***:***@192.168.1.25:554/stream1"

    plain = parse_and_sanitize_stream_url("rtsp://192.168.1.25:554/stream1")
    assert plain.has_credentials is False
    assert plain.raw_credentials is None
    assert plain.sanitized_url == "rtsp://192.168.1.25:554/stream1"
