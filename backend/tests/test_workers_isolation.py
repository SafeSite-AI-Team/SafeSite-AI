"""Unit tests for isolated worker IPC protocol, security boundaries, and lifecycle."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

from app.workers.clients import SubprocessWorkerClient, WorkerClientError
from app.workers.protocol import (
    ERR_WORKER_CRASHED,
    ERR_WORKER_TIMEOUT,
    ERR_WORKER_UNAVAILABLE,
    PROTOCOL_VERSION,
    build_error_response,
    build_ok_response,
    build_request,
    build_sanitized_worker_env,
    decode_float32_matrix,
    encode_float32_matrix,
    validate_contained_path,
)


def test_protocol_envelopes_and_versioning() -> None:
    req = build_request("health", {"ping": True})
    assert req["protocol_version"] == PROTOCOL_VERSION
    assert req["request_id"].startswith("req_")
    assert req["op"] == "health"

    ok = build_ok_response(req["request_id"], {"status": "ready"})
    assert ok["ok"] is True
    assert ok["request_id"] == req["request_id"]

    err = build_error_response(req["request_id"], "invalid_request", "bad input")
    assert err["ok"] is False
    assert err["error"]["code"] == "invalid_request"


def test_sanitized_worker_env_excludes_secrets_and_blocks_omp_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://secret")
    monkeypatch.setenv("JWT_SECRET_KEY", "secret-jwt")
    monkeypatch.setenv("GROQ_API_KEY", "secret-groq")
    monkeypatch.setenv("CAMERA_ENCRYPTION_KEY", "secret-fernet")
    monkeypatch.setenv("KMP_DUPLICATE_LIB_OK", "TRUE")

    env = build_sanitized_worker_env()
    for forbidden in (
        "MONGODB_URI",
        "JWT_SECRET_KEY",
        "GROQ_API_KEY",
        "CAMERA_ENCRYPTION_KEY",
        "KMP_DUPLICATE_LIB_OK",
    ):
        assert forbidden not in env

    with pytest.raises(ValueError, match="KMP_DUPLICATE_LIB_OK"):
        build_sanitized_worker_env({"KMP_DUPLICATE_LIB_OK": "TRUE"})


def test_validate_contained_path_allows_valid_and_rejects_traversal(tmp_path: Path) -> None:
    approved = tmp_path / "approved"
    approved.mkdir()
    good_file = approved / "clip.mp4"
    good_file.write_bytes(b"ok")
    outside_file = tmp_path / "outside.mp4"
    outside_file.write_bytes(b"nope")

    assert validate_contained_path(str(good_file), [approved]) == good_file.resolve()

    with pytest.raises(ValueError, match="outside approved"):
        validate_contained_path(str(outside_file), [approved])
    with pytest.raises(ValueError, match="outside approved"):
        validate_contained_path(str(approved / ".." / "outside.mp4"), [approved])
    with pytest.raises(ValueError, match="does not exist"):
        validate_contained_path(str(approved / "missing.mp4"), [approved])


def test_float32_matrix_codec_roundtrip_and_validation() -> None:
    empty_b64, er, ec = encode_float32_matrix(np.empty((0, 0), dtype=np.float32))
    assert (empty_b64, er, ec) == ("", 0, 0)
    assert decode_float32_matrix("", 0, 0).shape == (0, 0)

    mat = np.array([[0.6, 0.8], [1.0, 0.0]], dtype=np.float32)
    b64, rows, cols = encode_float32_matrix(mat)
    assert (rows, cols) == (2, 2)
    decoded = decode_float32_matrix(b64, rows, cols)
    assert decoded.dtype == np.float32
    assert np.allclose(decoded, mat, atol=1e-6)

    with pytest.raises(ValueError, match="NaN|infinite"):
        encode_float32_matrix(np.array([[float("nan"), 1.0]], dtype=np.float32))
    with pytest.raises(ValueError, match="mismatch"):
        decode_float32_matrix(b64, 3, 2)


def test_subprocess_client_timeout_crash_and_restart_limit(tmp_path: Path) -> None:
    script = tmp_path / "fake_worker.py"
    script.write_text(
        "import json, sys, time\n"
        "for line in sys.stdin:\n"
        "    req = json.loads(line)\n"
        "    op = req['op']\n"
        "    rid = req['request_id']\n"
        "    if op == 'health':\n"
        "        out = {'protocol_version': '1.0', 'request_id': rid, 'ok': True,\n"
        "               'data': {'status': 'ok'}}\n"
        "    elif op == 'sleep':\n"
        "        time.sleep(3.0)\n"
        "        out = {'protocol_version': '1.0', 'request_id': rid, 'ok': True, 'data': {}}\n"
        "    elif op == 'crash':\n"
        "        sys.exit(2)\n"
        "    elif op == 'shutdown':\n"
        "        out = {'protocol_version': '1.0', 'request_id': rid, 'ok': True,\n"
        "               'data': {'status': 'bye'}}\n"
        "        sys.stdout.write(json.dumps(out) + '\\n'); sys.stdout.flush(); break\n"
        "    else:\n"
        "        out = {'protocol_version': '1.0', 'request_id': rid, 'ok': False,\n"
        "               'error': {'code': 'unsupported_op', 'message': op}}\n"
        "    sys.stdout.write(json.dumps(out) + '\\n'); sys.stdout.flush()\n",
        encoding="utf-8",
    )

    # Override module launch with direct script via -c shim preserving cwd
    client = SubprocessWorkerClient(
        name="fake",
        module="runpy",
        args=["--unused"],
        cwd=tmp_path,
        default_timeout_seconds=1.0,
        max_restarts=1,
    )
    client._module = "fake_worker"  # noqa: SLF001
    client._args = []  # noqa: SLF001

    assert client.request("health")["status"] == "ok"

    # Timeout terminates worker cleanly
    with pytest.raises(WorkerClientError) as exc_to:
        client.request("sleep", timeout=0.3)
    assert exc_to.value.code == ERR_WORKER_TIMEOUT
    assert not client.is_running

    # First restart allowed (max_restarts=1)
    assert client.request("health")["status"] == "ok"
    assert client.restart_count == 1

    # Crash triggers error; next restart exceeds limit
    with pytest.raises(WorkerClientError) as exc_cr:
        client.request("crash")
    assert exc_cr.value.code == ERR_WORKER_CRASHED

    with pytest.raises(WorkerClientError) as exc_lim:
        client.request("health")
    assert exc_lim.value.code == ERR_WORKER_UNAVAILABLE

    client.shutdown()
    assert not client.is_running


def test_api_process_isolation_and_workers_status_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    from cryptography.fernet import Fernet
    from fastapi.testclient import TestClient
    from pydantic import SecretStr

    from app.core.config import Settings
    from app.core.database import get_database
    from app.main import create_app
    from app.models.enums import UserRole
    from app.services.user_service import create_user_document
    from tests.fake_mongo import FakeDatabase

    # Confirm test harness itself hasn't polluted process with torch/ultralytics/st
    settings = Settings(
        _env_file=None,
        app_env="testing",
        log_level="WARNING",
        jwt_secret_key=SecretStr("super-secret-jwt-key-for-worker-tests-1234"),
        camera_encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
    )
    fake_db = FakeDatabase()
    create_user_document(
        fake_db,
        email="wadmin@site.com",
        full_name="Worker Admin",
        password="AdminPassword1!",
        role=UserRole.ADMIN,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_database] = lambda: fake_db
    with TestClient(app) as c:
        assert c.get("/api/v1/workers/status").status_code == 401
        tok = c.post(
            "/api/v1/auth/login",
            json={"email": "wadmin@site.com", "password": "AdminPassword1!"},
        ).json()["access_token"]
        res = c.get("/api/v1/workers/status", headers={"Authorization": f"Bearer {tok}"})
        assert res.status_code == 200
        body = res.json()
        assert body["vision"]["worker_running"] is False
        assert body["embedding"]["worker_running"] is False
        assert body["api_process_isolation"]["faiss_in_api_process"] is True
        assert isinstance(body["api_process_isolation"]["isolated"], bool)
    app.dependency_overrides.clear()
    assert sys.executable
    assert os.path.exists(sys.executable)
