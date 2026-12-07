"""Lightweight sliding-window rate limiter for sensitive endpoints."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, status
from starlette.requests import HTTPConnection


class SlidingWindowLimiter:
    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a moment and try again.",
            )
        bucket.append(now)


api_limiter = SlidingWindowLimiter(max_requests=240, window_seconds=60)


async def rate_limit_dependency(connection: HTTPConnection) -> None:
    ip = connection.client.host if connection.client else "unknown"
    api_limiter.check(f"{ip}:{connection.url.path}")
