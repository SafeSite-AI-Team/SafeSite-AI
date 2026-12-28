"""Tests for opt-in remote Modal YOLO single-image inference and cached health checks."""

from __future__ import annotations

import io
import json
import logging
import urllib.error
import urllib.request
from typing import Any
from unittest.mock import MagicMock

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.dependencies import get_current_user
from app.core.exceptions import BadRequestError, ServiceUnavailableError
from app.main import create_app
from app.models.enums import UserRole
from app.vision import remote_detector

_MINIMAL_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
_MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
)
_TEST_API_KEY = "unit-test-modal-key-not-real"
_TEST_BASE_URL = "https://example-user--safesite-ai-yolo-ppe.modal.run"

_SAMPLE_HEALTH = {
    "status": "ready",
    "model_loaded": True,
    "model_file": "best.pt",
    "model_architecture": "YOLO/Detect",
    "sha256_verified": True,
    "device": "cpu",
    "class_count": 12,
    "class_names": [
        "helmet",
        "gloves",
        "vest",
        "boots",
        "goggles",
        "Person",
        "no_helmet",
        "no_goggle",
        "no_gloves",
        "no_boots",
        "forklift",
        "no_vest",
    ],
    "capabilities": {
        "class_names": [
            "helmet",
            "gloves",
            "vest",
            "boots",
            "goggles",
            "Person",
            "no_helmet",
            "no_goggle",
            "no_gloves",
            "no_boots",
            "forklift",
            "no_vest",
        ],
        "supports_person": True,
        "supports_helmet": True,
        "supports_no_helmet": True,
        "supports_vest": True,
        "supports_no_vest": True,
        "can_validate_helmet": True,
        "can_validate_vest": True,
    },
    "load_time_ms": 1120.5,
    "error": None,
}

_SAMPLE_DETECT = {
    "model_name": "best.pt",
    "model_architecture": "YOLO/Detect",
    "device": "cpu",
    "imgsz": 640,
    "confidence_threshold": 0.4,
    "iou_threshold": 0.5,
    "image_width": 640,
    "image_height": 480,
    "detections": [
        {
            "class_id": 0,
            "class_name": "helmet",
            "confidence": 0.9123,
            "bbox": {"x1": 10.5, "y1": 20.0, "x2": 100.25, "y2": 140.75},
        }
    ],
    "capabilities": _SAMPLE_HEALTH["capabilities"],
    "latency_ms": 135.4,
    "model_load_ms": 1120.5,
}


class _FakeHTTPResponse:
    def __init__(self, body: bytes | str, status: int = 200) -> None:
        self._raw = body.encode("utf-8") if isinstance(body, str) else body
        self.status = status

    def read(self, n: int = -1) -> bytes:
        return self._raw if n < 0 else self._raw[:n]

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *_: Any) -> None:
        return None


def _remote_settings(**overrides: Any) -> Settings:
    data: dict[str, Any] = {
        "_env_file": None,
        "mongodb_uri": "",
        "modal_yolo_enabled": True,
        "modal_yolo_base_url": _TEST_BASE_URL,
        "modal_yolo_api_key": _TEST_API_KEY,
        "modal_yolo_health_ttl_seconds": 60.0,
        "modal_yolo_max_image_mb": 10,
    }
    data.update(overrides)
    return Settings(**data)


def _supervisor_user() -> dict[str, Any]:
    return {
        "_id": ObjectId(),
        "email": "sup@example.com",
        "full_name": "Test Supervisor",
        "role": UserRole.SUPERVISOR.value,
        "is_active": True,
    }


@pytest.fixture(autouse=True)
def _reset_health_cache() -> None:
    remote_detector.clear_remote_health_cache()
    yield
    remote_detector.clear_remote_health_cache()


def test_modal_config_defaults_and_production_https_validation() -> None:
    default_cfg = Settings(_env_file=None, mongodb_uri="")
    assert default_cfg.modal_yolo_enabled is False
    assert default_cfg.modal_yolo_configured is False

    with pytest.raises(ValidationError, match="HTTPS"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            mongodb_uri="",
            cors_origins="https://app.example.com",
            jwt_secret_key="x" * 48,
            modal_yolo_enabled=True,
            modal_yolo_base_url="http://insecure.modal.run",
            modal_yolo_api_key=_TEST_API_KEY,
        )

    with pytest.raises(ValidationError, match="http"):
        Settings(
            _env_file=None,
            mongodb_uri="",
            modal_yolo_base_url="ftp://invalid.example.com",
        )


def test_cached_remote_model_status_avoids_repeated_wakeups_and_stays_truthful() -> None:
    settings = _remote_settings(modal_yolo_health_ttl_seconds=60.0)
    calls: list[urllib.request.Request] = []

    def fake_opener(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
        calls.append(req)
        assert req.full_url == f"{_TEST_BASE_URL}/health"
        assert req.get_header("X-api-key") is None  # Health check never sends API key
        return _FakeHTTPResponse(json.dumps(_SAMPLE_HEALTH))

    first = remote_detector.inspect_remote_model_status(settings, opener=fake_opener)
    second = remote_detector.inspect_remote_model_status(settings, opener=fake_opener)

    assert len(calls) == 1
    assert first["status"] == "ready"
    assert first["inference_backend"] == "remote_modal"
    assert first["video_processing_supported"] is False
    assert first["ultralytics_installed"] is False
    assert first["model_loaded"] is True
    assert first["inference_available"] is True
    assert first["can_validate_helmet"] is True
    assert first["can_validate_vest"] is True
    assert len(first["class_names"]) == 12
    # Returned copies must not mutate cached state.
    first["status"] = "mutated"
    assert second["status"] == "ready"


def test_remote_model_status_unconfigured_and_timeout_handling() -> None:
    missing_cfg = _remote_settings(modal_yolo_base_url="", modal_yolo_api_key="")
    unconf = remote_detector.inspect_remote_model_status(missing_cfg)
    assert unconf["status"] == "unconfigured"
    assert unconf["configured"] is False
    assert unconf["video_processing_supported"] is False

    calls = 0

    def timeout_opener(req: urllib.request.Request, timeout: float = 10.0) -> Any:
        nonlocal calls
        calls += 1
        raise urllib.error.URLError(TimeoutError("timed out"))

    cfg = _remote_settings()
    r1 = remote_detector.inspect_remote_model_status(cfg, opener=timeout_opener)
    r2 = remote_detector.inspect_remote_model_status(cfg, opener=timeout_opener)
    assert calls == 1  # Failure response cached briefly
    assert r1["status"] == "unavailable"
    assert r1["inference_available"] is False
    assert r2["status"] == "unavailable"


def test_validate_image_payload_rejects_bad_types_spoofing_empty_and_oversized() -> None:
    with pytest.raises(BadRequestError, match="empty"):
        remote_detector.validate_image_payload(
            data=b"", content_type="image/jpeg", filename="a.jpg", max_bytes=1024
        )
    with pytest.raises(BadRequestError, match="maximum allowed size"):
        remote_detector.validate_image_payload(
            data=_MINIMAL_JPEG + b"x" * 2048,
            content_type="image/jpeg",
            filename="big.jpg",
            max_bytes=1024,
        )
    with pytest.raises(BadRequestError, match="Unsupported image content type"):
        remote_detector.validate_image_payload(
            data=b"not an image", content_type="text/plain", filename="a.txt", max_bytes=1024
        )
    with pytest.raises(BadRequestError, match="supported image format"):
        remote_detector.validate_image_payload(
            data=b"plain text pretending to be jpeg",
            content_type="image/jpeg",
            filename="fake.jpg",
            max_bytes=1024,
        )

    safe_name, mime = remote_detector.validate_image_payload(
        data=_MINIMAL_PNG,
        content_type="application/octet-stream",
        filename='../../bad"\r\nname.png',
        max_bytes=1024,
    )
    assert mime == "image/png"
    assert "\r" not in safe_name and "\n" not in safe_name and ".." not in safe_name


def test_no_redirect_handler_blocks_redirects() -> None:
    handler = remote_detector._NoRedirectHandler()
    req = urllib.request.Request(_TEST_BASE_URL, headers={"X-API-Key": _TEST_API_KEY})
    assert handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example/") is None


def test_detect_image_with_modal_forwards_auth_and_handles_errors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = _remote_settings()
    captured: dict[str, Any] = {}

    def ok_opener(req: urllib.request.Request, timeout: float = 60.0) -> _FakeHTTPResponse:
        captured["url"] = req.full_url
        captured["key"] = req.get_header("X-api-key")
        captured["content_type"] = req.get_header("Content-type")
        captured["body"] = req.data
        return _FakeHTTPResponse(json.dumps(_SAMPLE_DETECT))

    resp = remote_detector.detect_image_with_modal(
        image_bytes=_MINIMAL_JPEG,
        filename="site.jpg",
        content_type="image/jpeg",
        settings=settings,
        confidence=0.4,
        iou=0.5,
        imgsz=640,
        opener=ok_opener,
    )
    assert resp.execution_mode == "remote_modal"
    assert resp.model_name == "best.pt"
    assert resp.detections[0].class_name == "helmet"
    assert captured["key"] == _TEST_API_KEY
    assert "confidence=0.4" in captured["url"]
    assert "iou=0.5" in captured["url"]
    assert "imgsz=640" in captured["url"]
    assert "multipart/form-data; boundary=" in captured["content_type"]
    assert b'name="file"' in captured["body"]
    assert _MINIMAL_JPEG in captured["body"]

    def _http_err(code: int):
        def _opener(req: urllib.request.Request, timeout: float = 60.0) -> Any:
            raise urllib.error.HTTPError(req.full_url, code, "err", None, None)

        return _opener

    with caplog.at_level(logging.WARNING):
        with pytest.raises(ServiceUnavailableError, match="authentication failed"):
            remote_detector.detect_image_with_modal(
                image_bytes=_MINIMAL_JPEG,
                filename="site.jpg",
                content_type="image/jpeg",
                settings=settings,
                opener=_http_err(401),
            )
        with pytest.raises(ServiceUnavailableError, match="redirected"):
            remote_detector.detect_image_with_modal(
                image_bytes=_MINIMAL_JPEG,
                filename="site.jpg",
                content_type="image/jpeg",
                settings=settings,
                opener=_http_err(307),
            )
        with pytest.raises(BadRequestError, match="rejected"):
            remote_detector.detect_image_with_modal(
                image_bytes=_MINIMAL_JPEG,
                filename="site.jpg",
                content_type="image/jpeg",
                settings=settings,
                opener=_http_err(413),
            )
        with pytest.raises(ServiceUnavailableError, match="unavailable"):
            remote_detector.detect_image_with_modal(
                image_bytes=_MINIMAL_JPEG,
                filename="site.jpg",
                content_type="image/jpeg",
                settings=settings,
                opener=_http_err(503),
            )
        with pytest.raises(ServiceUnavailableError, match="timed out"):
            remote_detector.detect_image_with_modal(
                image_bytes=_MINIMAL_JPEG,
                filename="site.jpg",
                content_type="image/jpeg",
                settings=settings,
                opener=lambda req, timeout=60.0: (_ for _ in ()).throw(
                    urllib.error.URLError(TimeoutError("timeout"))
                ),
            )
        # Invalid schema (confidence > 1.0)
        bad_det = {**_SAMPLE_DETECT["detections"][0], "confidence": 2.5}
        bad_schema = {**_SAMPLE_DETECT, "detections": [bad_det]}
        with pytest.raises(ServiceUnavailableError, match="invalid response"):
            remote_detector.detect_image_with_modal(
                image_bytes=_MINIMAL_JPEG,
                filename="site.jpg",
                content_type="image/jpeg",
                settings=settings,
                opener=lambda req, timeout=60.0: _FakeHTTPResponse(json.dumps(bad_schema)),
            )
        # Non-finite JSON NaN
        with pytest.raises(ServiceUnavailableError, match="invalid response"):
            remote_detector.detect_image_with_modal(
                image_bytes=_MINIMAL_JPEG,
                filename="site.jpg",
                content_type="image/jpeg",
                settings=settings,
                opener=lambda req, timeout=60.0: _FakeHTTPResponse('{"latency_ms": NaN}'),
            )

    assert _TEST_API_KEY not in caplog.text


def test_videos_api_preserves_local_default_and_serves_remote_detect_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Default local mode (MODAL_YOLO_ENABLED=false): remote adapter never called.
    local_settings = Settings(_env_file=None, mongodb_uri="", modal_yolo_enabled=False)
    app_local = create_app(settings=local_settings)
    app_local.dependency_overrides[get_settings] = lambda: local_settings
    app_local.dependency_overrides[get_current_user] = _supervisor_user
    remote_spy = MagicMock(side_effect=AssertionError("Must not call remote Modal when disabled"))
    monkeypatch.setattr(remote_detector, "_open_request", remote_spy)

    with TestClient(app_local) as client:
        ms = client.get("/api/v1/videos/model-status")
        assert ms.status_code == 200
        assert ms.json()["inference_backend"] == "local"
        assert ms.json()["video_processing_supported"] is True

        det = client.post(
            "/api/v1/videos/detect-image",
            files={"file": ("site.jpg", io.BytesIO(_MINIMAL_JPEG), "image/jpeg")},
        )
        assert det.status_code == 503
    remote_spy.assert_not_called()

    # 2. Unauthenticated detect-image returns 401.
    app_unauth = create_app(settings=_remote_settings())
    with TestClient(app_unauth) as client:
        assert (
            client.post(
                "/api/v1/videos/detect-image",
                files={"file": ("site.jpg", io.BytesIO(_MINIMAL_JPEG), "image/jpeg")},
            ).status_code
            == 401
        )

    # 3. Authenticated remote mode works end-to-end with mocked Modal responses.
    remote_cfg = _remote_settings()
    app_remote = create_app(settings=remote_cfg)
    app_remote.dependency_overrides[get_settings] = lambda: remote_cfg
    app_remote.dependency_overrides[get_current_user] = _supervisor_user

    def mocked_open(req: urllib.request.Request, *, timeout_seconds: float, opener: Any = None):
        if req.method == "GET":
            return _FakeHTTPResponse(json.dumps(_SAMPLE_HEALTH))
        assert req.get_header("X-api-key") == _TEST_API_KEY
        return _FakeHTTPResponse(json.dumps(_SAMPLE_DETECT))

    monkeypatch.setattr(remote_detector, "_open_request", mocked_open)

    with TestClient(app_remote) as client:
        ms_ok = client.get("/api/v1/videos/model-status")
        assert ms_ok.status_code == 200
        body = ms_ok.json()
        assert body["status"] == "ready"
        assert body["inference_backend"] == "remote_modal"
        assert body["video_processing_supported"] is False
        assert body["ultralytics_installed"] is False
        assert _TEST_API_KEY not in ms_ok.text

        det_ok = client.post(
            "/api/v1/videos/detect-image?confidence=0.4&iou=0.5&imgsz=640",
            files={"file": ("site.jpg", io.BytesIO(_MINIMAL_JPEG), "image/jpeg")},
        )
        assert det_ok.status_code == 200
        det_body = det_ok.json()
        assert det_body["execution_mode"] == "remote_modal"
        assert det_body["detections"][0]["class_name"] == "helmet"
        assert _TEST_API_KEY not in det_ok.text

        bad = client.post(
            "/api/v1/videos/detect-image",
            files={"file": ("note.txt", io.BytesIO(b"hello"), "text/plain")},
        )
        assert bad.status_code == 400
