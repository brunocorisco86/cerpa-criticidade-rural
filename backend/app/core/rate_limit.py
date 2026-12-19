"""Lightweight bounded sliding-window rate limiter for brute-force protection.

Uses only Python stdlib collections (zero Redis dependency, tiny RAM footprint).
"""

import time
from collections import deque

from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    def __init__(self, *, max_requests: int = 10, window_seconds: int = 60, max_keys: int = 1024):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds

        if key not in self._buckets and len(self._buckets) >= self.max_keys:
            # Drop the oldest key to keep memory strictly bounded
            oldest_key = next(iter(self._buckets))
            self._buckets.pop(oldest_key, None)

        bucket = self._buckets.setdefault(key, deque())
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Muitas tentativas. Aguarde um minuto e tente novamente.",
            )
        bucket.append(now)

    def reset(self) -> None:
        self._buckets.clear()


login_rate_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)
