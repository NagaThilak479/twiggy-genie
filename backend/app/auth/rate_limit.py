"""Thread-safe sliding-window HTTP rate limiter (zero external dependencies).

Protects authentication, expensive AI agent, and sensitive order mutation endpoints
without interfering with legitimate multi-turn ordering sessions.
Keys strictly on authenticated user ID (when valid Bearer JWT is present) or the
real client IP (`request.client.host`), ignoring untrusted spoofed `X-Forwarded-For` headers.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Deque, Dict, Optional, Tuple


class SlidingWindowRateLimiter:
    """In-memory per-key sliding-window limiter with bounded memory cleanup."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = {}
        self._last_sweep = time.monotonic()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check(self, key: str, limit: int, now: Optional[float] = None) -> Tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        if limit <= 0:
            return True, 0, 0
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        with self._lock:
            # Periodic sweep prevents unbounded growth on long-running single-worker processes
            if (ts - self._last_sweep) >= self.window_seconds:
                stale_keys = [
                    k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff
                ]
                for k in stale_keys:
                    self._buckets.pop(k, None)
                self._last_sweep = ts

            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= limit:
                oldest = dq[0]
                retry_after = max(1, int(math.ceil(self.window_seconds - (ts - oldest))))
                return False, 0, retry_after

            dq.append(ts)
            remaining = max(0, limit - len(dq))
            return True, remaining, 0


rate_limiter = SlidingWindowRateLimiter(window_seconds=60)
