"""Per-org API rate limiting with sliding window counters."""
from __future__ import annotations

import time
import threading


class RateLimiter:
    """In-memory sliding-window rate limiter keyed by org_id."""

    def __init__(self, requests_per_minute: int = 60, requests_per_hour: int = 600):
        self.rpm = requests_per_minute
        self.rph = requests_per_hour
        self._windows: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, dict]:
        now = time.time()
        with self._lock:
            timestamps = self._windows.setdefault(key, [])
            # Prune older than 1 hour
            cutoff = now - 3600
            timestamps[:] = [t for t in timestamps if t > cutoff]

            minute_count = sum(1 for t in timestamps if t > now - 60)
            hour_count = len(timestamps)

            if minute_count >= self.rpm:
                retry_after = 60 - (now - timestamps[-self.rpm])
                return False, {"retry_after": max(1, int(retry_after)), "limit": "per_minute"}
            if hour_count >= self.rph:
                retry_after = 3600 - (now - timestamps[-self.rph])
                return False, {"retry_after": max(1, int(retry_after)), "limit": "per_hour"}

            timestamps.append(now)
            return True, {"remaining_minute": self.rpm - minute_count - 1,
                          "remaining_hour": self.rph - hour_count - 1}

    def reset(self, key: str) -> None:
        with self._lock:
            self._windows.pop(key, None)
