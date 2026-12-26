"""Isolated FastAPI E2E backend server for SafeSite AI Phase 8.1 Playwright tests.

Safety guarantees:
- Never connects to MongoDB Atlas (asserts MONGODB_URI is empty before booting).
- Never reads or modifies backend/storage/ (all files stay in a temporary directory).
- Never spawns YOLO or Sentence Transformers workers or calls Groq Cloud.
- Uses ephemeral random JWT/Fernet keys and ephemeral test accounts passed via env vars.
- Seeds clearly labeled synthetic E2E fixtures only inside the in-memory FakeDatabase.
"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from cryptography.fernet import Fernet
import numpy as np
import uvicorn

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[2]
BACKEND_DIR = REPO_ROOT / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TMP_ROOT = Path(tempfile.mkdtemp(prefix="safesite_e2e_"))
STORAGE_DIR = TMP_ROOT / "storage"
atexit.register(lambda: shutil.rmtree(TMP_ROOT, ignore_errors=True))

ADMIN_EMAIL = os.environ.get("E2E_ADMIN_EMAIL", "e2e-admin@example.com").strip()
ADMIN_PASSWORD = os.environ.get("E2E_ADMIN_PASSWORD", "").strip()
SUP_EMAIL = os.environ.get("E2E_SUP_EMAIL", "e2e-supervisor@example.com").strip()
SUP_PASSWORD = os.environ.get("E2E_SUP_PASSWORD", "").strip()
PORT = int(os.environ.get("E2E_BACKEND_PORT", "8010"))

if not ADMIN_PASSWORD or not SUP_PASSWORD:
    raise SystemExit(
        "E2E_ADMIN_PASSWORD and E2E_SUP_PASSWORD must be supplied via environment variables."
    )

# Force empty external service secrets before importing app modules so lifespan()
# never touches live MongoDB Atlas, Groq Cloud, backend/storage/, or YOLO weights.
os.environ.update(
    {
        "APP_ENV": "testing",
        "LOG_LEVEL": "WARNING",
        "LOG_FORMAT": "console",
        "MONGODB_URI": "",
        "DATABASE_NAME": "safesite_ai_e2e_isolated",
        "GROQ_API_KEY": "",
        "GROQ_MODEL": "",
        "YOLO_MODEL_PATH": "",
        "JWT_SECRET_KEY": Fernet.generate_key().decode("utf-8"),
        "CAMERA_ENCRYPTION_KEY": Fernet.generate_key().decode("utf-8"),
        "AUTH_RATE_LIMIT_ENABLED": "false",
        "CORS_ORIGINS": (
            '["http://127.0.0.1:5174","http://localhost:5174","http://127.0.0.1:5173"]'
        ),
        "STORAGE_DIR": str(STORAGE_DIR),
        "UPLOAD_DIR": str(STORAGE_DIR / "uploads"),
        "EVIDENCE_DIR": str(STORAGE_DIR / "evidence"),
        "REPORTS_DIR": str(STORAGE_DIR / "reports"),
        "DOCUMENTS_DIR": str(STORAGE_DIR / "documents"),
        "FAISS_DIR": str(STORAGE_DIR / "faiss"),
        "MODELS_DIR": str(STORAGE_DIR / "models"),
        "FAISS_INDEX_PATH": str(STORAGE_DIR / "faiss" / "index.faiss"),
        "VIDEO_MAX_UPLOAD_MB": "5",
        "DOCUMENT_MAX_UPLOAD_MB": "5",
    }
)

from app.api.v1.ai import get_embedding_provider, get_vector_store  # noqa: E402
from app.api.v1.health import get_db_manager  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.database import MongoDBManager, get_database  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.common import (  # noqa: E402
    CAMERAS_COLLECTION,
    EVIDENCE_COLLECTION,
    INCIDENTS_COLLECTION,
    SAFETY_RULES_COLLECTION,
    ZONES_COLLECTION,
    serialize_id,
)
from app.models.enums import (  # noqa: E402
    CameraStatus,
    CameraType,
    IncidentEventType,
    IncidentStatus,
    RuleSeverity,
    RuleType,
    UserRole,
    ZoneType,
)
from app.rag.embeddings import EmbeddingUnavailableError  # noqa: E402
from app.rag.vector_store import FAISSVectorStore  # noqa: E402
from app.services.user_service import create_user_document  # noqa: E402
from app.vision.evidence_store import save_evidence_frame  # noqa: E402
from app.vision.schemas import BoundingBox  # noqa: E402
from tests.fake_mongo import FakeDatabase  # noqa: E402


class _UnavailableEmbeddingProvider:
    """Truthful embedding stub preventing PyTorch worker spawns during isolated E2E tests."""

    @property
    def model_name(self) -> str:
        return "sentence-transformers/all-MiniLM-L6-v2"

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        raise EmbeddingUnavailableError(
            "Isolated E2E mode: embedding worker disabled to avoid PyTorch startup."
        )


def _create_fixture_frame(label: str) -> np.ndarray:
    """Render a clearly labeled non-photographic fixture card (never a real site frame)."""
    import cv2  # noqa: PLC0415

    canvas = np.full((360, 640, 3), fill_value=(40, 22, 11), dtype=np.uint8)
    cv2.rectangle(canvas, (20, 20), (620, 340), (22, 115, 249), 2)
    cv2.putText(
        canvas,
        "SYNTHETIC E2E TEST FIXTURE",
        (42, 120),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        "NOT A REAL CAMERA FRAME OR YOLO DETECTION",
        (42, 165),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (160, 210, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        label[:50],
        (42, 220),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (200, 200, 200),
        1,
        cv2.LINE_AA,
    )
    return canvas


def _seed_isolated_data(db: FakeDatabase, settings: Settings) -> None:
    now = datetime.now(tz=UTC)
    create_user_document(
        db,
        email=ADMIN_EMAIL,
        full_name="E2E Administrator",
        password=ADMIN_PASSWORD,
        role=UserRole.ADMIN,
        department="Safety QA",
    )
    sup_doc = create_user_document(
        db,
        email=SUP_EMAIL,
        full_name="E2E Supervisor",
        password=SUP_PASSWORD,
        role=UserRole.SUPERVISOR,
        department="Tower A QA",
    )
    sup_id = serialize_id(sup_doc["_id"])

    # Camera 1 is assigned to the E2E supervisor; Camera 2 is Admin-only.
    db[CAMERAS_COLLECTION].insert_one(
        {
            "camera_id": "CAM-E2E-01",
            "camera_name": "North Gate Fixture",
            "location": "Sector A",
            "description": "Isolated E2E assigned camera fixture.",
            "camera_type": CameraType.VIDEO_FILE.value,
            "stream_url_redacted": None,
            "stream_url_encrypted": None,
            "has_stream_credentials": False,
            "status": CameraStatus.ONLINE.value,
            "assigned_supervisor_ids": [sup_id],
            "created_at": now,
            "updated_at": now,
        }
    )
    db[CAMERAS_COLLECTION].insert_one(
        {
            "camera_id": "CAM-E2E-02",
            "camera_name": "Restricted Yard Fixture",
            "location": "Sector B (Unassigned)",
            "description": "Isolated E2E unassigned camera fixture for RBAC tests.",
            "camera_type": CameraType.RTSP.value,
            "stream_url_redacted": None,
            "stream_url_encrypted": None,
            "has_stream_credentials": False,
            "status": CameraStatus.UNKNOWN.value,
            "assigned_supervisor_ids": [],
            "created_at": now,
            "updated_at": now,
        }
    )

    db[ZONES_COLLECTION].insert_one(
        {
            "zone_id": "ZONE-E2E-01",
            "zone_name": "Loading Bay Fixture",
            "camera_id": "CAM-E2E-01",
            "zone_type": ZoneType.RESTRICTED.value,
            "description": "Isolated E2E polygon fixture.",
            "coordinates": [
                {"x": 0.1, "y": 0.2},
                {"x": 0.8, "y": 0.2},
                {"x": 0.8, "y": 0.8},
                {"x": 0.1, "y": 0.8},
            ],
            "enabled": True,
            "created_at": now,
            "updated_at": now,
        }
    )

    db[SAFETY_RULES_COLLECTION].insert_one(
        {
            "rule_id": "RULE-E2E-01",
            "rule_name": "Fixture Hard Hat Rule",
            "rule_type": RuleType.HELMET_COMPLIANCE.value,
            "severity": RuleSeverity.HIGH.value,
            "description": "Isolated E2E fixture rule.",
            "enabled": True,
            "camera_ids": ["CAM-E2E-01"],
            "zone_ids": ["ZONE-E2E-01"],
            "created_at": now,
            "updated_at": now,
        }
    )

    # Seed two synthetic fixture incidents with real JPEG files inside TMP_ROOT only.
    fixtures = [
        (
            "inc_e2e_fixture_001",
            "ev_e2e_fixture_001",
            "CAM-E2E-01",
            "ZONE-E2E-01",
            IncidentEventType.MISSING_HELMET,
            RuleSeverity.HIGH,
            "CAM-E2E-01 assigned incident fixture",
        ),
        (
            "inc_e2e_unassigned_002",
            "ev_e2e_unassigned_002",
            "CAM-E2E-02",
            None,
            IncidentEventType.RESTRICTED_ZONE_ENTRY,
            RuleSeverity.CRITICAL,
            "CAM-E2E-02 admin-only incident fixture",
        ),
    ]
    for inc_id, ev_id, cam_id, zone_id, event_type, severity, label in fixtures:
        saved = save_evidence_frame(
            _create_fixture_frame(label),
            evidence_dir=settings.evidence_dir,
            label=f"E2E FIXTURE {event_type.value}",
            bbox=BoundingBox(x1=120, y1=80, x2=520, y2=300),
        )
        db[INCIDENTS_COLLECTION].insert_one(
            {
                "incident_id": inc_id,
                "event_type": event_type.value,
                "status": IncidentStatus.OPEN.value,
                "severity": severity.value,
                "camera_id": cam_id,
                "video_id": "vid_e2e_fixture",
                "zone_id": zone_id,
                "rule_id": "RULE-E2E-01",
                "rule_name": "Fixture Hard Hat Rule",
                "track_id": 1,
                "confidence": 0.91,
                "frame_index": 5,
                "timestamp_seconds": 1.0,
                "timestamp": now,
                "bbox": {"x1": 120, "y1": 80, "x2": 520, "y2": 300},
                "details": (
                    "ISOLATED E2E FIXTURE: Synthetic record used exclusively for Playwright "
                    "browser verification (not a real YOLO model detection)."
                ),
                "evidence_id": ev_id,
                "processing_metadata": {"source": "e2e_fixture"},
                "created_at": now,
                "updated_at": now,
            }
        )
        db[EVIDENCE_COLLECTION].insert_one(
            {
                "evidence_id": ev_id,
                "incident_id": inc_id,
                "video_id": "vid_e2e_fixture",
                "camera_id": cam_id,
                "media_type": saved.media_type.value,
                "relative_path": saved.relative_path,
                "size_bytes": saved.size_bytes,
                "sha256": saved.sha256,
                "width": saved.width,
                "height": saved.height,
                "frame_index": 5,
                "timestamp_seconds": 1.0,
                "captured_at": now,
                "created_at": now,
            }
        )


def build_isolated_app():
    get_settings.cache_clear()
    settings = get_settings()
    assert not settings.mongodb_configured, "Refusing to start E2E server with MONGODB_URI set!"
    assert not settings.groq_configured, "Refusing to start E2E server with GROQ_API_KEY set!"
    assert not settings.yolo_model_path, "Refusing to start E2E server with YOLO_MODEL_PATH set!"
    settings.ensure_storage_dirs()

    fake_db = FakeDatabase(name="safesite_ai_e2e_isolated")
    _seed_isolated_data(fake_db, settings)
    isolated_manager = MongoDBManager(settings=settings)
    isolated_store = FAISSVectorStore(index_path=settings.faiss_index_path)
    unavailable_embedder = _UnavailableEmbeddingProvider()

    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_database] = lambda: fake_db
    app.dependency_overrides[get_db_manager] = lambda: isolated_manager
    app.dependency_overrides[get_vector_store] = lambda: isolated_store
    app.dependency_overrides[get_embedding_provider] = lambda: unavailable_embedder
    return app


if __name__ == "__main__":
    application = build_isolated_app()
    uvicorn.run(application, host="127.0.0.1", port=PORT, log_level="warning")
