"""Application configuration powered by Pydantic Settings.

All secrets and environment-specific values are loaded from environment
variables or ``backend/.env``. No credentials are hardcoded.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = BACKEND_ROOT / ".env"


class Settings(BaseSettings):
    """Central configuration schema for the SafeSite AI backend."""

    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        populate_by_name=True,
        hide_input_in_errors=True,
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "SafeSite AI"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production", "testing"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # --- Server ---
    host: str = "127.0.0.1"
    port: int = 8000

    # --- CORS ---
    # Supports comma-separated strings ("http://a,http://b") or JSON lists ('["http://a"]').
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ]

    # --- Logging ---
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["console", "json"] = "console"

    # --- MongoDB Atlas ---
    mongodb_uri: SecretStr = SecretStr("")
    mongodb_db_name: str = Field(
        default="safesite_ai",
        validation_alias=AliasChoices("DATABASE_NAME", "MONGODB_DB_NAME"),
    )
    mongodb_server_selection_timeout_ms: int = Field(default=5000, ge=500)
    mongodb_connect_timeout_ms: int = Field(default=5000, ge=500)
    mongodb_socket_timeout_ms: int = Field(default=10000, ge=500)
    mongodb_max_pool_size: int = Field(default=50, ge=1)
    mongodb_min_pool_size: int = Field(default=5, ge=0)
    mongodb_max_idle_time_ms: int = Field(default=60000, ge=0)

    # --- Storage directories ---
    storage_dir: Path = Path("storage")
    upload_dir: Path = Path("storage/uploads")
    evidence_dir: Path = Path("storage/evidence")
    reports_dir: Path = Path("storage/reports")
    documents_dir: Path = Path("storage/documents")
    faiss_dir: Path = Path("storage/faiss")
    models_dir: Path = Path("storage/models")

    # --- Phase 2+: Auth & Security ---
    jwt_secret_key: SecretStr = SecretStr("")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=60, ge=1)
    camera_encryption_key: SecretStr = SecretStr("")
    admin_bootstrap_email: str = ""
    admin_bootstrap_password: SecretStr = SecretStr("")
    admin_bootstrap_full_name: str = "System Administrator"

    # --- Phase 3: Computer Vision & Video Processing ---
    yolo_model_path: str = ""
    yolo_confidence_threshold: float = Field(default=0.35, ge=0.05, le=1.0)
    yolo_iou_threshold: float = Field(default=0.45, ge=0.05, le=1.0)
    yolo_tracker: str = "bytetrack.yaml"
    video_max_upload_mb: int = Field(default=200, ge=1)
    video_allowed_extensions: Annotated[list[str], NoDecode] = [
        ".mp4",
        ".avi",
        ".mov",
        ".mkv",
        ".webm",
    ]
    video_frame_interval: int = Field(default=5, ge=1)
    ppe_temporal_window_frames: int = Field(default=3, ge=1)
    incident_dedup_cooldown_seconds: float = Field(default=30.0, ge=0.0)
    tracker_max_missing_frames: int = Field(default=15, ge=1)

    # --- Phase 4: Generative AI (Groq Cloud) ---
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = ""
    groq_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    groq_max_retries: int = Field(default=2, ge=0, le=5)
    groq_max_completion_tokens: int = Field(default=1024, ge=64, le=8192)
    groq_temperature: float = Field(default=0.2, ge=0.0, le=1.0)

    # --- Phase 4: Documents & RAG (FAISS + Sentence Transformers) ---
    document_max_upload_mb: int = Field(default=25, ge=1, le=200)
    document_allowed_extensions: Annotated[list[str], NoDecode] = [".pdf", ".docx", ".txt"]
    document_max_extracted_chars: int = Field(default=500_000, ge=1000)
    rag_chunk_size: int = Field(default=800, ge=100, le=4000)
    rag_chunk_overlap: int = Field(default=150, ge=0, le=1000)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    rag_min_score: float = Field(default=0.25, ge=0.0, le=1.0)
    chat_max_history_messages: int = Field(default=6, ge=0, le=20)
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    faiss_index_path: Path = Path("storage/faiss/index.faiss")

    # --- Phase 6.7: Isolated Subprocess Workers (OpenMP safety) ---
    worker_request_timeout_seconds: float = Field(default=300.0, ge=5.0, le=1800.0)
    worker_health_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    worker_embedding_timeout_seconds: float = Field(default=180.0, ge=5.0, le=600.0)
    worker_max_restarts: int = Field(default=3, ge=0, le=10)
    worker_embedding_max_batch_size: int = Field(default=64, ge=1, le=256)
    worker_embedding_max_text_chars: int = Field(default=16000, ge=256, le=100_000)
    worker_yolo_imgsz: int = Field(default=640, ge=160, le=1920)

    # --- Phase 7: Hardening & Camera Diagnostics ---
    auth_rate_limit_enabled: bool = True
    auth_rate_limit_max_requests: int = Field(default=20, ge=1, le=1000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    camera_probe_timeout_seconds: float = Field(default=3.0, ge=0.5, le=15.0)

    # --- Prometheus Monitoring & Optional LLM Cost Estimation ---
    metrics_enabled: bool = True
    metrics_token: SecretStr = SecretStr("")
    llm_input_cost_per_1m_tokens: float = Field(default=0.0, ge=0.0)
    llm_output_cost_per_1m_tokens: float = Field(default=0.0, ge=0.0)

    # --- Grafana Cloud Prometheus Remote Write (optional outbound push) ---
    grafana_remote_write_enabled: bool = False
    grafana_remote_write_url: str = ""
    grafana_remote_write_username: str = ""
    grafana_remote_write_api_token: SecretStr = SecretStr("")
    grafana_remote_write_interval_seconds: int = Field(default=60, ge=15, le=600)
    grafana_remote_write_timeout_seconds: float = Field(default=10.0, ge=1.0, le=30.0)
    grafana_remote_write_job: str = "safesite-ai-backend"
    grafana_remote_write_instance: str = "render"

    # --- Optional Remote Modal YOLO Inference (single-image opt-in; local YOLO unchanged) ---
    modal_yolo_enabled: bool = False
    modal_yolo_base_url: str = ""
    modal_yolo_api_key: SecretStr = SecretStr("")
    modal_yolo_timeout_seconds: float = Field(default=60.0, ge=1.0, le=180.0)
    modal_yolo_health_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    modal_yolo_health_ttl_seconds: float = Field(default=60.0, ge=0.0, le=3600.0)
    modal_yolo_max_image_mb: int = Field(default=10, ge=1, le=20)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Accept either a Python list, JSON array string, or comma-separated string."""
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON value must be a list of strings.")
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        raise ValueError("CORS_ORIGINS must be a list or comma-separated string.")

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Allow lowercase log level values from environment variables."""
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("log_format", mode="before")
    @classmethod
    def normalize_log_format(cls, value: object) -> object:
        """Allow uppercase log format values from environment variables."""
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def normalize_api_prefix(cls, value: str) -> str:
        """Ensure API prefix starts with '/' and has no trailing slash."""
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/") or "/api/v1"

    @field_validator("mongodb_uri")
    @classmethod
    def validate_mongodb_uri_scheme(cls, value: SecretStr) -> SecretStr:
        """Validate URI scheme when set without echoing the credentialed URI in errors."""
        raw = value.get_secret_value().strip()
        if raw and not raw.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError("MONGODB_URI must start with 'mongodb://' or 'mongodb+srv://'.")
        return value

    @model_validator(mode="after")
    def validate_mongodb_pool_bounds(self) -> Settings:
        """Ensure minimum pool size does not exceed maximum pool size."""
        if self.mongodb_min_pool_size > self.mongodb_max_pool_size:
            raise ValueError("MONGODB_MIN_POOL_SIZE cannot exceed MONGODB_MAX_POOL_SIZE.")
        return self

    @model_validator(mode="after")
    def resolve_storage_paths(self) -> Settings:
        """Resolve relative storage paths anchored to the ``backend/`` directory."""
        for field_name in (
            "storage_dir",
            "upload_dir",
            "evidence_dir",
            "reports_dir",
            "documents_dir",
            "faiss_dir",
            "models_dir",
            "faiss_index_path",
        ):
            path: Path = getattr(self, field_name)
            if not path.is_absolute():
                object.__setattr__(self, field_name, (BACKEND_ROOT / path).resolve())
        if self.yolo_model_path.strip():
            model_p = Path(self.yolo_model_path.strip())
            if not model_p.is_absolute():
                object.__setattr__(self, "yolo_model_path", str((BACKEND_ROOT / model_p).resolve()))
        return self

    @field_validator("video_allowed_extensions", mode="before")
    @classmethod
    def parse_video_extensions(cls, value: object) -> list[str]:
        """Accept list, JSON array, or comma-separated video extensions normalized to lowercase."""
        items: list[str]
        if isinstance(value, list):
            items = [str(item).strip().lower() for item in value if str(item).strip()]
        elif isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("VIDEO_ALLOWED_EXTENSIONS JSON value must be a list.")
                items = [str(item).strip().lower() for item in parsed if str(item).strip()]
            else:
                items = [ext.strip().lower() for ext in raw.split(",") if ext.strip()]
        else:
            raise ValueError("VIDEO_ALLOWED_EXTENSIONS must be a list or comma-separated string.")
        return [ext if ext.startswith(".") else f".{ext}" for ext in items]

    @field_validator("document_allowed_extensions", mode="before")
    @classmethod
    def parse_document_extensions(cls, value: object) -> list[str]:
        """Accept list, JSON array, or comma-separated document extensions."""
        items: list[str]
        if isinstance(value, list):
            items = [str(item).strip().lower() for item in value if str(item).strip()]
        elif isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("DOCUMENT_ALLOWED_EXTENSIONS JSON value must be a list.")
                items = [str(item).strip().lower() for item in parsed if str(item).strip()]
            else:
                items = [ext.strip().lower() for ext in raw.split(",") if ext.strip()]
        else:
            raise ValueError("DOCUMENT_ALLOWED_EXTENSIONS must be a list or comma-separated.")
        return [ext if ext.startswith(".") else f".{ext}" for ext in items]

    @model_validator(mode="after")
    def validate_rag_chunk_bounds(self) -> Settings:
        """Ensure chunk overlap is strictly smaller than chunk size."""
        if self.rag_chunk_overlap >= self.rag_chunk_size:
            raise ValueError("RAG_CHUNK_OVERLAP must be less than RAG_CHUNK_SIZE.")
        return self

    @model_validator(mode="after")
    def validate_production_security(self) -> Settings:
        """Enforce stricter security defaults when ``APP_ENV=production``.

        Preserves unconfigured startup for initial ``/api/v1/health`` checks,
        but fails fast on overtly insecure configured values.
        """
        if self.app_env != "production":
            return self
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS cannot contain wildcard '*' when APP_ENV=production.")
        jwt_secret = self.jwt_secret_key.get_secret_value().strip()
        if jwt_secret and len(jwt_secret) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be at least 32 characters when APP_ENV=production."
            )
        camera_key = self.camera_encryption_key.get_secret_value().strip()
        if camera_key:
            from cryptography.fernet import Fernet  # noqa: PLC0415

            try:
                Fernet(camera_key.encode("utf-8"))
            except (ValueError, TypeError) as exc:
                raise ValueError(
                    "CAMERA_ENCRYPTION_KEY must be a valid Fernet key when APP_ENV=production."
                ) from exc
        rw_url = self.grafana_remote_write_url.strip()
        if rw_url and not rw_url.startswith("https://"):
            raise ValueError(
                "GRAFANA_REMOTE_WRITE_URL must use HTTPS when APP_ENV=production."
            )
        modal_url = self.modal_yolo_base_url.strip()
        if modal_url and not modal_url.startswith("https://"):
            raise ValueError(
                "MODAL_YOLO_BASE_URL must use HTTPS when APP_ENV=production."
            )
        return self

    @field_validator("modal_yolo_base_url")
    @classmethod
    def validate_modal_yolo_url_scheme(cls, value: str) -> str:
        """Restrict remote Modal inference URLs to HTTP(S)."""
        raw = value.strip().rstrip("/")
        if raw and not raw.startswith(("https://", "http://")):
            raise ValueError("MODAL_YOLO_BASE_URL must start with 'https://' or 'http://'.")
        return raw

    @property
    def modal_yolo_configured(self) -> bool:
        """Return True when remote Modal inference is enabled and fully configured."""
        return bool(
            self.modal_yolo_enabled
            and self.modal_yolo_base_url.strip()
            and self.modal_yolo_api_key.get_secret_value().strip()
        )

    @property
    def modal_yolo_max_image_bytes(self) -> int:
        """Maximum allowed image upload size for remote single-image detection."""
        return self.modal_yolo_max_image_mb * 1024 * 1024

    @field_validator("grafana_remote_write_url")
    @classmethod
    def validate_remote_write_url_scheme(cls, value: str) -> str:
        """Restrict Remote Write endpoint URLs to HTTP(S)."""
        raw = value.strip()
        if raw and not raw.startswith(("https://", "http://")):
            raise ValueError("GRAFANA_REMOTE_WRITE_URL must start with 'https://' or 'http://'.")
        return raw

    @property
    def grafana_remote_write_configured(self) -> bool:
        """Return True when Remote Write is explicitly enabled and credentials are set."""
        return bool(
            self.grafana_remote_write_enabled
            and self.grafana_remote_write_url.strip()
            and self.grafana_remote_write_username.strip()
            and self.grafana_remote_write_api_token.get_secret_value().strip()
        )

    @property
    def groq_configured(self) -> bool:
        """Return True when both GROQ_API_KEY and GROQ_MODEL are configured."""
        return bool(self.groq_api_key.get_secret_value().strip() and self.groq_model.strip())

    @property
    def document_max_upload_bytes(self) -> int:
        """Maximum allowed safety document upload size in bytes."""
        return self.document_max_upload_mb * 1024 * 1024

    @property
    def faiss_meta_path(self) -> Path:
        """Sidecar JSON mapping file paired atomically with ``faiss_index_path``."""
        return self.faiss_index_path.with_suffix(".meta.json")

    @property
    def yolo_model_configured(self) -> bool:
        """Return True if a non-empty YOLO model weights path is configured."""
        return bool(self.yolo_model_path.strip())

    @property
    def video_max_upload_bytes(self) -> int:
        """Maximum allowed video upload size in bytes."""
        return self.video_max_upload_mb * 1024 * 1024

    @property
    def database_name(self) -> str:
        """Alias exposing the configured MongoDB database name."""
        return self.mongodb_db_name

    @property
    def mongodb_configured(self) -> bool:
        """Return True if a non-empty MongoDB URI has been supplied."""
        return bool(self.mongodb_uri.get_secret_value().strip())

    @property
    def jwt_configured(self) -> bool:
        """Return True if a sufficiently strong JWT secret key is configured."""
        return len(self.jwt_secret_key.get_secret_value().strip()) >= 16

    @property
    def camera_encryption_configured(self) -> bool:
        """Return True if a camera stream encryption key is configured."""
        return bool(self.camera_encryption_key.get_secret_value().strip())

    @property
    def cors_allow_credentials(self) -> bool:
        """Disable credentials when wildcard origin '*' is configured (CORS spec)."""
        return "*" not in self.cors_origins

    def ensure_storage_dirs(self) -> dict[str, bool]:
        """Create required local storage directories if missing and report existence."""
        dirs = {
            "storage": self.storage_dir,
            "uploads": self.upload_dir,
            "evidence": self.evidence_dir,
            "reports": self.reports_dir,
            "documents": self.documents_dir,
            "faiss": self.faiss_dir,
            "models": self.models_dir,
        }
        status: dict[str, bool] = {}
        for name, directory in dirs.items():
            directory.mkdir(parents=True, exist_ok=True)
            status[name] = directory.is_dir()
        return status


@lru_cache
def get_settings() -> Settings:
    """Return a cached singleton Settings instance."""
    return Settings()
