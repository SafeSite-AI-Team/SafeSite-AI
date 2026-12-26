"""Thread-safe bounded in-memory sliding-window rate limiter for auth endpoints."""

from __future__ import annotations

import collections
import threading
import time


class SlidingWindowRateLimiter:
    """In-memory per-key sliding-window limiter with bounded key capacity.

    Suitable for single-worker deployments. Multi-worker production deployments
    should enforce shared limits at the reverse proxy or API gateway (e.g., Nginx/Redis).
    """

    def __init__(self, *, max_keys: int = 10_000) -> None:
        self._max_keys = max_keys
        self._lock = threading.Lock()
        self._buckets: dict[str, collections.deque[float]] = {}

    def allow(self, key: str, *, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        """Record a hit for ``key`` and return ``(allowed, retry_after_seconds)``."""
        now = time.monotonic()
        cutoff = now - float(window_seconds)
        with self._lock:
            if len(self._buckets) >= self._max_keys and key not in self._buckets:
                # Evict expired buckets first, then oldest key if still full.
                expired = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for k in expired:
                    self._buckets.pop(k, None)
                if len(self._buckets) >= self._max_keys:
                    self._buckets.pop(next(iter(self._buckets)), None)

            bucket = self._buckets.setdefault(key, collections.deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_requests:
                retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
