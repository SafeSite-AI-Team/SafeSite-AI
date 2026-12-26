"""Lightweight Prometheus Remote Write 1.0 pusher for Grafana Cloud.

Uses only the Python standard library (``struct``, ``base64``, ``threading``,
``urllib.request``) plus ``cramjam`` for raw Snappy block compression — zero
``gcc``, zero ``libsnappy-dev``, zero ``protoc`` / ``google-protobuf``, and no
extra collector container required on Render Free (512 MB RAM).

Prometheus Remote Write 1.0 wire schema (proto3):
  message WriteRequest { repeated TimeSeries timeseries = 1; }
  message TimeSeries   { repeated Label labels = 1; repeated Sample samples = 2; }
  message Label        { string name = 1; string value = 2; }
  message Sample       { double value = 1; int64 timestamp = 2; }
"""

from __future__ import annotations

import base64
import logging
import math
import re
import struct
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from prometheus_client import CollectorRegistry

from app.core.config import Settings
from app.core.metrics import METRICS_REGISTRY

logger = logging.getLogger(__name__)

_LABEL_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
REMOTE_WRITE_VERSION = "0.1.0"
USER_AGENT = "safesite-ai-remote-write/1.0"


def _encode_varint(value: int) -> bytes:
    """Encode an integer as an unsigned protobuf base-128 varint (64-bit two's complement)."""
    n = value & 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    while n >= 0x80:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def _encode_tag(field_number: int, wire_type: int) -> bytes:
    return _encode_varint((field_number << 3) | wire_type)


def _encode_bytes_field(field_number: int, data: bytes) -> bytes:
    return _encode_tag(field_number, 2) + _encode_varint(len(data)) + data


def _encode_string_field(field_number: int, text: str) -> bytes:
    return _encode_bytes_field(field_number, text.encode("utf-8"))


def _encode_label(name: str, value: str) -> bytes:
    return _encode_string_field(1, name) + _encode_string_field(2, value)


def _encode_sample(value: float, timestamp_ms: int) -> bytes:
    # Wire type 1 = fixed 64-bit little-endian double; wire type 0 = int64 varint ms.
    val_field = _encode_tag(1, 1) + struct.pack("<d", float(value))
    ts_field = _encode_tag(2, 0) + _encode_varint(int(timestamp_ms))
    return val_field + ts_field


def encode_write_request(
    series: list[tuple[list[tuple[str, str]], float, int]],
) -> bytes:
    """Serialize ``[(labels, value, timestamp_ms), ...]`` into a ``WriteRequest`` protobuf."""
    buf = bytearray()
    for raw_labels, value, timestamp_ms in series:
        if not math.isfinite(value):
            continue
        # Deduplicate, drop empty/invalid labels, and sort lexicographically (spec requirement).
        dedup: dict[str, str] = {}
        for k, v in raw_labels:
            if not k or not v or not _LABEL_NAME_RE.match(k):
                continue
            dedup[k] = str(v)
        if "__name__" not in dedup:
            continue
        ts_buf = bytearray()
        for k in sorted(dedup.keys(), key=lambda s: s.encode("utf-8")):
            ts_buf.extend(_encode_bytes_field(1, _encode_label(k, dedup[k])))
        ts_buf.extend(_encode_bytes_field(2, _encode_sample(value, timestamp_ms)))
        buf.extend(_encode_bytes_field(1, bytes(ts_buf)))
    return bytes(buf)


def collect_registry_series(
    registry: CollectorRegistry,
    *,
    base_labels: dict[str, str] | None = None,
    now_ms: int | None = None,
) -> list[tuple[list[tuple[str, str]], float, int]]:
    """Collect Prometheus samples from ``registry`` into Remote Write tuples."""
    default_ts = int(now_ms if now_ms is not None else time.time() * 1000)
    extra = {k: str(v) for k, v in (base_labels or {}).items() if k and v}
    series: list[tuple[list[tuple[str, str]], float, int]] = []

    for family in registry.collect():
        for sample in family.samples:
            if sample.name.endswith("_created"):
                continue
            val = float(sample.value)
            if not math.isfinite(val):
                continue
            labels_map: dict[str, str] = {"__name__": sample.name}
            for k, v in extra.items():
                labels_map.setdefault(k, v)
            for k, v in (sample.labels or {}).items():
                if k and v != "":
                    labels_map[k] = str(v)
            ts_ms = (
                int(float(sample.timestamp) * 1000)
                if sample.timestamp is not None
                else default_ts
            )
            series.append((list(labels_map.items()), val, ts_ms))
    return series


def compress_snappy_raw(payload: bytes) -> bytes:
    """Compress protobuf bytes with raw Snappy block format required by Remote Write 1.0."""
    import cramjam  # noqa: PLC0415

    return bytes(cramjam.snappy.compress_raw(payload))


def build_remote_write_headers(username: str, api_token: str) -> dict[str, str]:
    """Build spec-compliant Prometheus Remote Write 1.0 HTTP headers."""
    creds = f"{username}:{api_token}".encode()
    basic = base64.b64encode(creds).decode("ascii")
    return {
        "Authorization": f"Basic {basic}",
        "Content-Type": "application/x-protobuf",
        "Content-Encoding": "snappy",
        "X-Prometheus-Remote-Write-Version": REMOTE_WRITE_VERSION,
        "User-Agent": USER_AGENT,
    }


def push_metrics_once(
    *,
    registry: CollectorRegistry,
    url: str,
    username: str,
    api_token: str,
    timeout_seconds: float = 10.0,
    base_labels: dict[str, str] | None = None,
    opener: Any | None = None,
) -> bool:
    """Encode, raw-Snappy compress, and POST metrics once. Returns True on HTTP 200/204.

    Never logs tokens, Authorization headers, or raw response bodies.
    """
    try:
        series = collect_registry_series(registry, base_labels=base_labels)
        if not series:
            return True
        raw_pb = encode_write_request(series)
        if not raw_pb:
            return True
        compressed = compress_snappy_raw(raw_pb)
        headers = build_remote_write_headers(username, api_token)
        req = urllib.request.Request(url, data=compressed, headers=headers, method="POST")
        open_fn = opener if opener is not None else urllib.request.urlopen
        with open_fn(req, timeout=timeout_seconds) as resp:
            status_code = int(getattr(resp, "status", 0) or resp.getcode() or 0)
        if status_code in (200, 204):
            return True
        logger.warning(
            "Grafana Remote Write returned unexpected status.",
            extra={"status_code": status_code},
        )
        return False
    except urllib.error.HTTPError as exc:
        logger.warning(
            "Grafana Remote Write HTTP error.",
            extra={"status_code": int(getattr(exc, "code", 0) or 0)},
        )
        return False
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning(
            "Grafana Remote Write network error.",
            extra={"error_type": type(exc).__name__},
        )
        return False
    except Exception as exc:
        logger.warning(
            "Grafana Remote Write failed unexpectedly.",
            extra={"error_type": type(exc).__name__},
        )
        return False


class RemoteWritePusher:
    """Manages a single daemon thread pushing metrics to Grafana Cloud on an interval."""

    def __init__(self, registry: CollectorRegistry = METRICS_REGISTRY) -> None:
        self._registry = registry
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._config: dict[str, Any] | None = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self, settings: Settings) -> bool:
        """Start the background pusher when explicitly enabled and fully configured."""
        if not settings.grafana_remote_write_configured:
            return False
        token = settings.grafana_remote_write_api_token.get_secret_value().strip()
        url = settings.grafana_remote_write_url.strip()
        username = settings.grafana_remote_write_username.strip()
        interval = max(15.0, float(settings.grafana_remote_write_interval_seconds))
        timeout = max(1.0, float(settings.grafana_remote_write_timeout_seconds))
        base_labels = {
            "job": settings.grafana_remote_write_job.strip() or "safesite-ai-backend",
            "env": settings.app_env,
            "instance": settings.grafana_remote_write_instance.strip() or "render",
        }
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return True
            self._stop_event.clear()
            self._config = {
                "url": url,
                "username": username,
                "api_token": token,
                "interval": interval,
                "timeout": timeout,
                "base_labels": base_labels,
            }
            thread = threading.Thread(
                target=self._run_loop,
                name="grafana-remote-write",
                daemon=True,
            )
            self._thread = thread
            thread.start()
        logger.info(
            "Grafana Prometheus Remote Write pusher started.",
            extra={
                "interval_seconds": interval,
                "job": base_labels["job"],
                "instance": base_labels["instance"],
            },
        )
        return True

    def _run_loop(self) -> None:
        failures = 0
        while not self._stop_event.is_set():
            cfg = self._config
            if cfg is None:
                return
            backoff = 0.0
            if failures > 0:
                backoff = min(cfg["interval"] * (2 ** min(failures - 1, 3)), 300.0)
            wait_seconds = backoff if backoff > 0.0 else cfg["interval"]
            if self._stop_event.wait(timeout=wait_seconds):
                return
            ok = push_metrics_once(
                registry=self._registry,
                url=cfg["url"],
                username=cfg["username"],
                api_token=cfg["api_token"],
                timeout_seconds=cfg["timeout"],
                base_labels=cfg["base_labels"],
            )
            failures = 0 if ok else failures + 1

    def stop(self, *, flush: bool = True, flush_timeout_seconds: float = 5.0) -> None:
        """Stop the background thread and optionally perform one final short flush."""
        with self._lock:
            thread = self._thread
            cfg = self._config
            self._thread = None
            self._config = None
            self._stop_event.set()
        if thread is not None:
            thread.join(timeout=2.0)
        if flush and cfg is not None:
            push_metrics_once(
                registry=self._registry,
                url=cfg["url"],
                username=cfg["username"],
                api_token=cfg["api_token"],
                timeout_seconds=min(float(cfg["timeout"]), flush_timeout_seconds),
                base_labels=cfg["base_labels"],
            )
            logger.info("Grafana Prometheus Remote Write pusher stopped.")


remote_write_pusher = RemoteWritePusher()
