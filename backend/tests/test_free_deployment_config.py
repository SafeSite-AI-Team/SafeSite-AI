"""Unit tests for the $0/month Render Free deployment configuration and report fallback."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml
from bson import ObjectId

from app.core.config import Settings
from app.core.exceptions import ForbiddenError
from app.models.enums import UserRole
from app.services import report_service

REPO_ROOT = Path(__file__).resolve().parents[2]

_FORBIDDEN_FREE_DEPS = (
    "torch",
    "torchvision",
    "sentence-transformers",
    "transformers",
    "ultralytics",
    "faiss-cpu",
    "opencv-python",
    "lap",
)


def test_requirements_free_excludes_heavy_ml_and_preserves_groq() -> None:
    req_path = REPO_ROOT / "backend" / "requirements-free.txt"
    assert req_path.is_file()
    active_lines = [
        line.strip().lower()
        for line in req_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    pkg_names = [line.split(">=")[0].split("==")[0].split("[")[0] for line in active_lines]

    for forbidden in _FORBIDDEN_FREE_DEPS:
        assert not any(
            pkg == forbidden or pkg.startswith(f"{forbidden}-") for pkg in pkg_names
        ), f"{forbidden} must stay excluded from free tier"

    for required in (
        "fastapi",
        "uvicorn",
        "pymongo",
        "pwdlib",
        "pyjwt",
        "cryptography",
        "groq",
        "fastembed",
    ):
        assert required in pkg_names, f"{required} is required for free tier"


def test_dockerfile_free_pins_python311_and_safe_single_worker_cmd() -> None:
    dockerfile_path = REPO_ROOT / "backend" / "Dockerfile.free"
    assert dockerfile_path.is_file()
    text = dockerfile_path.read_text(encoding="utf-8")

    assert "FROM python:3.11-slim" in text
    assert "requirements-free.txt" in text
    assert "INSTALL_ULTRALYTICS=false" in text
    assert "ENV KMP_DUPLICATE_LIB_OK" not in text
    assert "download.pytorch.org" not in text
    assert "--workers 1" in text
    assert '--forwarded-allow-ips \\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\\"' in text

    cmd_lines = [line for line in text.splitlines() if line.startswith("CMD ")]
    assert len(cmd_lines) == 1
    cmd_array = json.loads(cmd_lines[0][4:])
    assert cmd_array[0] == "sh"


def test_render_free_yaml_uses_free_plan_with_no_paid_disk() -> None:
    free_path = REPO_ROOT / "render.free.yaml"
    paid_path = REPO_ROOT / "render.yaml"
    assert free_path.is_file()
    assert paid_path.is_file()

    free_cfg = yaml.safe_load(free_path.read_text(encoding="utf-8"))
    svc = free_cfg["services"][0]
    assert svc["plan"] == "free"
    assert "disk" not in svc
    assert svc["dockerfilePath"] == "./Dockerfile.free"
    assert svc["rootDir"] == "backend"
    assert svc["healthCheckPath"] == "/api/v1/health"
    assert svc["autoDeploy"] is False
    assert svc["numInstances"] == 1

    env_map = {item["key"]: item for item in svc["envVars"]}
    assert env_map["INSTALL_ULTRALYTICS"]["value"] == "false"
    assert env_map["APP_ENV"]["value"] == "production"
    assert env_map["DEBUG"]["value"] == "false"
    for secret_key in (
        "MONGODB_URI",
        "JWT_SECRET_KEY",
        "CAMERA_ENCRYPTION_KEY",
        "GROQ_API_KEY",
        "GROQ_MODEL",
        "CORS_ORIGINS",
    ):
        assert env_map[secret_key]["sync"] is False

    # Paid reference must remain unchanged
    paid_cfg = yaml.safe_load(paid_path.read_text(encoding="utf-8"))
    assert paid_cfg["services"][0]["plan"] == "standard"
    assert paid_cfg["services"][0]["disk"]["mountPath"] == "/var/data/safesite_ai"


def test_report_download_regenerates_missing_file_from_mongodb(tmp_path: Path) -> None:
    owner_id = str(ObjectId())
    now = datetime(2026, 12, 26, 6, 0, tzinfo=UTC)
    report_doc = {
        "_id": ObjectId(),
        "report_id": "rep_free_fallback_test",
        "period": "DAILY",
        "period_start": now,
        "period_end": now,
        "camera_scope": None,
        "is_global_scope": True,
        "statistics": {"total_incidents": 3, "by_severity": {"HIGH": 2, "LOW": 1}},
        "narrative": "Summary generated via Groq.",
        "narrative_status": "generated",
        "narrative_warning": None,
        "model": "openai/gpt-oss-120b",
        "stored_filename": "rep_free_fallback_test.json",
        "generated_by": owner_id,
        "created_at": now,
    }

    mock_col = MagicMock()
    mock_col.find_one.return_value = report_doc
    mock_db = MagicMock()
    mock_db.__getitem__.return_value = mock_col

    settings = Settings(_env_file=None, reports_dir=tmp_path / "reports", mongodb_uri="")
    admin_user = {"_id": ObjectId(), "role": UserRole.ADMIN.value}
    other_supervisor = {"_id": ObjectId(), "role": UserRole.SUPERVISOR.value}

    # Unauthorized supervisor must still be rejected before regenerating any file.
    with pytest.raises(ForbiddenError):
        report_service.get_report_download_file(
            mock_db,
            report_id="rep_free_fallback_test",
            current_user=other_supervisor,
            settings=settings,
        )
    assert not (tmp_path / "reports" / "rep_free_fallback_test.json").exists()

    # Authorized admin receives regenerated artifact without mutating MongoDB.
    file_path = report_service.get_report_download_file(
        mock_db,
        report_id="rep_free_fallback_test",
        current_user=admin_user,
        settings=settings,
    )
    assert file_path.is_file()
    loaded = json.loads(file_path.read_text(encoding="utf-8"))
    assert loaded["report_id"] == "rep_free_fallback_test"
    assert loaded["statistics"]["total_incidents"] == 3
    assert loaded["narrative"] == "Summary generated via Groq."
    assert loaded["period_start"] == now.isoformat()
    mock_col.insert_one.assert_not_called()
    mock_col.update_one.assert_not_called()
    mock_col.delete_one.assert_not_called()
