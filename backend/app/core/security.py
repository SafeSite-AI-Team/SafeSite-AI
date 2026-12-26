"""Security utilities: Argon2 password hashing, JWT tokens, and camera secret encryption.

All secrets are loaded from environment-backed ``Settings``. No keys are hardcoded
and stream URLs containing credentials are redacted before logging or returning.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import unquote, urlsplit, urlunsplit

import jwt
from cryptography.fernet import Fernet, InvalidToken
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError
from app.models.enums import UserRole

_password_hasher = PasswordHash((Argon2Hasher(),))


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return _password_hasher.verify(plain_password, password_hash)
    except Exception:
        return False


def _get_jwt_secret(settings: Settings) -> str:
    secret = settings.jwt_secret_key.get_secret_value().strip()
    if len(secret) < 16:
        raise ServiceUnavailableError(
            message="JWT authentication is not configured.",
            detail="Set a strong JWT_SECRET_KEY (at least 16 characters) in backend/.env.",
        )
    return secret


@dataclass(frozen=True, slots=True)
class AccessTokenData:
    """Metadata returned after minting a JWT access token."""

    token: str
    jti: str
    expires_at: datetime
    expires_in: int


def create_access_token(
    *,
    subject: str,
    role: UserRole,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> AccessTokenData:
    """Create a signed JWT access token with unique ``jti`` for revocation."""
    secret = _get_jwt_secret(settings)
    now = datetime.now(UTC)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )
    expires_at = now + delta
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role.value,
        "jti": jti,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)
    return AccessTokenData(
        token=token,
        jti=jti,
        expires_at=expires_at,
        expires_in=int(delta.total_seconds()),
    )


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Decode and strictly validate a signed JWT access token."""
    secret = _get_jwt_secret(settings)
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "jti", "exp", "iat", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError(
            message="Authentication token has expired.",
            error_code="token_expired",
        ) from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError(
            message="Invalid authentication token.",
            error_code="invalid_token",
        ) from exc

    if payload.get("type") != "access":
        raise UnauthorizedError(
            message="Invalid token type.",
            error_code="invalid_token",
        )
    return payload


def _get_fernet(settings: Settings) -> Fernet:
    key = settings.camera_encryption_key.get_secret_value().strip()
    if not key:
        raise ServiceUnavailableError(
            message="Camera credential encryption is not configured.",
            detail="Set CAMERA_ENCRYPTION_KEY (Fernet key) in backend/.env.",
        )
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise ServiceUnavailableError(
            message="Camera credential encryption key is invalid.",
            detail="CAMERA_ENCRYPTION_KEY must be a valid Fernet key.",
        ) from exc


def encrypt_secret(plaintext: str, settings: Settings) -> str:
    """Encrypt sensitive camera credentials using Fernet symmetric encryption."""
    fernet = _get_fernet(settings)
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str, settings: Settings) -> str:
    """Decrypt a Fernet-encrypted camera credential value."""
    fernet = _get_fernet(settings)
    try:
        return fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ServiceUnavailableError(
            message="Stored camera credentials could not be decrypted.",
            detail="Verify CAMERA_ENCRYPTION_KEY matches the key used during encryption.",
        ) from exc


@dataclass(frozen=True, slots=True)
class ParsedStreamURL:
    """Split camera stream URL separating safe display URL from secret credentials."""

    sanitized_url: str
    has_credentials: bool
    raw_credentials: str | None


def parse_and_sanitize_stream_url(stream_url: str) -> ParsedStreamURL:
    """Extract embedded userinfo credentials from a camera URL and redact them.

    Never returns raw credentials inside ``sanitized_url``.
    """
    cleaned = stream_url.strip()
    if not cleaned:
        return ParsedStreamURL(sanitized_url="", has_credentials=False, raw_credentials=None)

    parts = urlsplit(cleaned)
    if parts.username is not None or parts.password is not None:
        user = unquote(parts.username or "")
        password = unquote(parts.password or "")
        raw_credentials = f"{user}:{password}" if password else user

        host = parts.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = f":{parts.port}" if parts.port is not None else ""
        sanitized_netloc = f"***:***@{host}{port}"
        sanitized_url = urlunsplit(
            (parts.scheme, sanitized_netloc, parts.path, parts.query, parts.fragment)
        )
        return ParsedStreamURL(
            sanitized_url=sanitized_url,
            has_credentials=True,
            raw_credentials=raw_credentials,
        )

    return ParsedStreamURL(sanitized_url=cleaned, has_credentials=False, raw_credentials=None)
