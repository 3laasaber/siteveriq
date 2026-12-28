"""Per-org API rate limiting with sliding window counters."""
from __future__ import annotations

import math
import threading
import time
from bisect import bisect_right


class RateLimiter:
    """In-memory sliding-window rate limiter keyed by org_id."""

    def __init__(self, requests_per_minute: int = 60, requests_per_hour: int = 600):
        self.rpm = requests_per_minute
        self.rph = requests_per_hour
        self._windows: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, dict]:
        now = time.monotonic()
        with self._lock:
            timestamps = self._windows.setdefault(key, [])
            # Prune older than 1 hour
            del timestamps[:bisect_right(timestamps, now - 3600)]

            hour_count = len(timestamps)
            minute_count = hour_count - bisect_right(timestamps, now - 60)

            if minute_count >= self.rpm:
                retry_after = 60 - (now - timestamps[-self.rpm])
                return False, {"retry_after": max(1, math.ceil(retry_after)), "limit": "per_minute"}
            if hour_count >= self.rph:
                retry_after = 3600 - (now - timestamps[-self.rph])
                return False, {"retry_after": max(1, math.ceil(retry_after)), "limit": "per_hour"}

            timestamps.append(now)
            return True, {"remaining_minute": self.rpm - minute_count - 1,
                          "remaining_hour": self.rph - hour_count - 1}

    def reset(self, key: str) -> None:
        with self._lock:
            self._windows.pop(key, None)
