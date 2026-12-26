"""Unit tests for lightweight Prometheus Remote Write 1.0 integration."""

from __future__ import annotations

import base64
import logging
import math
import struct
import urllib.error
from unittest.mock import MagicMock, patch

import cramjam
import pytest
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram
from pydantic import ValidationError

from app.core.config import Settings
from app.core.remote_write import (
    REMOTE_WRITE_VERSION,
    RemoteWritePusher,
    build_remote_write_headers,
    collect_registry_series,
    compress_snappy_raw,
    encode_write_request,
    push_metrics_once,
)
from app.main import create_app


# --- Independent wire-format decoder verifying Prometheus Remote Write 1.0 bytes ---
def _decode_varint(data: bytes, pos: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7


def _decode_label(data: bytes) -> tuple[str, str]:
    pos = 0
    name = ""
    value = ""
    while pos < len(data):
        tag, pos = _decode_varint(data, pos)
        field_num, wire_type = tag >> 3, tag & 0x07
        assert wire_type == 2
        length, pos = _decode_varint(data, pos)
        chunk = data[pos : pos + length].decode("utf-8")
        pos += length
        if field_num == 1:
            name = chunk
        elif field_num == 2:
            value = chunk
    return name, value


def _decode_sample(data: bytes) -> tuple[float, int]:
    pos = 0
    value = 0.0
    ts = 0
    while pos < len(data):
        tag, pos = _decode_varint(data, pos)
        field_num, wire_type = tag >> 3, tag & 0x07
        if field_num == 1:
            assert wire_type == 1
            (value,) = struct.unpack("<d", data[pos : pos + 8])
            pos += 8
        elif field_num == 2:
            assert wire_type == 0
            ts, pos = _decode_varint(data, pos)
    return value, ts


def _decode_write_request(
    raw: bytes,
) -> list[tuple[list[tuple[str, str]], list[tuple[float, int]]]]:
    pos = 0
    out = []
    while pos < len(raw):
        tag, pos = _decode_varint(raw, pos)
        field_num, wire_type = tag >> 3, tag & 0x07
        assert field_num == 1 and wire_type == 2
        ts_len, pos = _decode_varint(raw, pos)
        ts_data = raw[pos : pos + ts_len]
        pos += ts_len

        tpos = 0
        labels = []
        samples = []
        while tpos < len(ts_data):
            ttag, tpos = _decode_varint(ts_data, tpos)
            tfield, twire = ttag >> 3, ttag & 0x07
            assert twire == 2
            mlen, tpos = _decode_varint(ts_data, tpos)
            mdata = ts_data[tpos : tpos + mlen]
            tpos += mlen
            if tfield == 1:
                labels.append(_decode_label(mdata))
            elif tfield == 2:
                samples.append(_decode_sample(mdata))
        out.append((labels, samples))
    return out


def test_protobuf_and_raw_snappy_round_trip_matches_remote_write_v1() -> None:
    registry = CollectorRegistry()
    counter = Counter("demo_requests_total", "demo", ("method", "route"), registry=registry)
    counter.labels(method="GET", route="/api/v1/health").inc(7)
    gauge = Gauge("demo_temp_c", "temp", registry=registry)
    gauge.set(36.5)
    hist = Histogram("demo_latency_seconds", "lat", buckets=(0.1, 1.0), registry=registry)
    hist.observe(0.25)

    series = collect_registry_series(
        registry,
        base_labels={"job": "safesite-ai-backend", "env": "production", "instance": "render"},
        now_ms=1766770000123,
    )
    # Include invalid NaN and duplicate/empty labels to verify sanitization rules.
    series.append(([("__name__", "skip_nan")], math.nan, 1766770000123))
    series.append(([("z", "1"), ("empty", ""), ("__name__", "demo_sorted"), ("a", "2")], 0.0, 99))

    encoded = encode_write_request(series)
    compressed = compress_snappy_raw(encoded)
    decompressed = bytes(cramjam.snappy.decompress_raw(compressed))
    assert decompressed == encoded

    decoded = _decode_write_request(decompressed)
    assert decoded

    names = set()
    for labels, samples in decoded:
        label_names = [k for k, _ in labels]
        assert label_names == sorted(label_names, key=lambda s: s.encode("utf-8"))
        assert len(label_names) == len(set(label_names))
        assert all(v != "" for _, v in labels)
        label_dict = dict(labels)
        metric_name = label_dict["__name__"]
        assert not metric_name.endswith("_created")
        assert metric_name != "skip_nan"
        assert len(samples) == 1
        assert math.isfinite(samples[0][0])
        names.add(metric_name)

        if metric_name == "demo_requests_total":
            assert label_dict["job"] == "safesite-ai-backend"
            assert label_dict["method"] == "GET"
            assert label_dict["route"] == "/api/v1/health"
            assert samples[0] == (7.0, 1766770000123)
        elif metric_name == "demo_sorted":
            assert label_names == ["__name__", "a", "z"]
            assert samples[0] == (0.0, 99)

    assert "demo_requests_total" in names
    assert "demo_temp_c" in names
    assert "demo_latency_seconds_bucket" in names
    assert "demo_latency_seconds_count" in names
    assert "demo_latency_seconds_sum" in names


def test_headers_and_config_secret_handling() -> None:
    fake_token = "glc_test_placeholder_not_real"
    headers = build_remote_write_headers("3883303", fake_token)
    assert headers["Content-Type"] == "application/x-protobuf"
    assert headers["Content-Encoding"] == "snappy"
    assert headers["X-Prometheus-Remote-Write-Version"] == REMOTE_WRITE_VERSION
    expected_b64 = base64.b64encode(f"3883303:{fake_token}".encode()).decode("ascii")
    assert headers["Authorization"] == f"Basic {expected_b64}"

    settings = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        cors_origins="https://app.example.com",
        jwt_secret_key="a" * 48,
        grafana_remote_write_enabled=True,
        grafana_remote_write_url="https://prometheus.example.net/api/prom/push",
        grafana_remote_write_username="3883303",
        grafana_remote_write_api_token=fake_token,
    )
    assert settings.grafana_remote_write_configured is True
    assert fake_token not in repr(settings)

    with pytest.raises(ValidationError, match="HTTPS"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            cors_origins="https://app.example.com",
            jwt_secret_key="a" * 48,
            grafana_remote_write_url="http://insecure.example.net/api/prom/push",
        )


def test_push_metrics_once_handles_success_and_errors_without_leaking_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    registry = CollectorRegistry()
    Counter("rw_ok_total", "ok", registry=registry).inc()
    secret = "glc_super_secret_mock_token_xyz"
    captured = {}

    class _FakeResp:
        def __init__(self, status: int) -> None:
            self.status = status

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _ok_opener(req, timeout):
        captured["method"] = req.get_method()
        captured["url"] = req.full_url
        captured["timeout"] = timeout
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        captured["data"] = req.data
        return _FakeResp(204)

    assert push_metrics_once(
        registry=registry,
        url="https://prometheus.example.net/api/prom/push",
        username="3883303",
        api_token=secret,
        timeout_seconds=7.0,
        base_labels={"job": "safesite"},
        opener=_ok_opener,
    )
    assert captured["method"] == "POST"
    assert captured["headers"]["content-encoding"] == "snappy"
    assert captured["headers"]["content-type"] == "application/x-protobuf"
    assert captured["headers"]["x-prometheus-remote-write-version"] == "0.1.0"
    assert bytes(cramjam.snappy.decompress_raw(captured["data"]))

    with caplog.at_level(logging.WARNING):
        http_err = urllib.error.HTTPError(
            "https://prometheus.example.net/api/prom/push", 429, "Too Many Requests", {}, None
        )
        assert not push_metrics_once(
            registry=registry,
            url="https://prometheus.example.net/api/prom/push",
            username="3883303",
            api_token=secret,
            opener=MagicMock(side_effect=http_err),
        )
        assert not push_metrics_once(
            registry=registry,
            url="https://prometheus.example.net/api/prom/push",
            username="3883303",
            api_token=secret,
            opener=MagicMock(side_effect=urllib.error.URLError(f"boom {secret}")),
        )
    assert secret not in caplog.text


def test_pusher_disabled_when_unconfigured_and_flushes_on_stop() -> None:
    registry = CollectorRegistry()
    Counter("rw_lifecycle_total", "life", registry=registry).inc()
    pusher = RemoteWritePusher(registry=registry)

    disabled = Settings(_env_file=None, grafana_remote_write_enabled=True)
    assert pusher.start(disabled) is False
    assert pusher.is_running is False

    enabled = Settings(
        _env_file=None,
        grafana_remote_write_enabled=True,
        grafana_remote_write_url="https://prometheus.example.net/api/prom/push",
        grafana_remote_write_username="3883303",
        grafana_remote_write_api_token="glc_test_lifecycle_token",
        grafana_remote_write_interval_seconds=60,
    )
    with patch("app.core.remote_write.push_metrics_once", return_value=True) as mock_push:
        assert pusher.start(enabled) is True
        assert pusher.is_running is True
        pusher.stop(flush=True)
        assert pusher.is_running is False
        assert mock_push.call_count == 1


def test_app_lifespan_starts_and_stops_pusher_and_preserves_metrics_auth() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri="",
        metrics_enabled=True,
        metrics_token="metrics-scrape-token-test",
        grafana_remote_write_enabled=True,
        grafana_remote_write_url="https://prometheus.example.net/api/prom/push",
        grafana_remote_write_username="3883303",
        grafana_remote_write_api_token="glc_test_lifespan_token",
    )
    with (
        patch("app.main.get_settings", new=lambda: settings),
        patch("app.main.remote_write_pusher.start") as mock_start,
        patch("app.main.remote_write_pusher.stop") as mock_stop,
    ):
        app = create_app(settings=settings)
        with TestClient(app) as client:
            mock_start.assert_called_once_with(settings)
            assert client.get("/metrics").status_code == 401
            ok = client.get(
                "/metrics", headers={"Authorization": "Bearer metrics-scrape-token-test"}
            )
            assert ok.status_code == 200
            assert "safesite_http_requests_total" in ok.text
        mock_stop.assert_called_once_with(flush=True)
