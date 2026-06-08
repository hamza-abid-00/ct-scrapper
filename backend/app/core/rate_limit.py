"""In-memory rate limiter for scraper-trigger style endpoints.

The development document (§5.2) requires rate limiting on scrape-trigger
endpoints to prevent abuse. This is a lightweight in-process limiter that
covers the single-instance native deployment; in a multi-instance production
deployment back this with Redis instead.
"""

from __future__ import annotations

import time
from collections import deque
from threading import Lock
from typing import Deque

from fastapi import HTTPException, Request, status

from app.core.config import settings


class _SlidingWindowLimiter:
    """Tracks per-key request timestamps and enforces two rules:

    1. A minimum interval between consecutive requests.
    2. A maximum number of requests within the last hour.
    """

    def __init__(self) -> None:
        self._timestamps: dict[str, Deque[float]] = {}
        self._lock = Lock()

    def check(
        self,
        key: str,
        min_interval_seconds: int,
        max_per_hour: int,
    ) -> tuple[bool, str | None]:
        now = time.monotonic()
        with self._lock:
            stamps = self._timestamps.setdefault(key, deque())
            cutoff = now - 3600
            while stamps and stamps[0] < cutoff:
                stamps.popleft()

            if stamps and (now - stamps[-1]) < min_interval_seconds:
                wait = int(min_interval_seconds - (now - stamps[-1]))
                return False, f"Too many requests. Wait {wait}s between scrape triggers."

            if len(stamps) >= max_per_hour:
                return False, f"Hourly limit of {max_per_hour} scrape triggers reached."

            stamps.append(now)
            return True, None


_limiter = _SlidingWindowLimiter()


async def scrape_trigger_rate_limit(request: Request) -> None:
    """FastAPI dependency: rate-limits scrape trigger calls per client IP."""

    client_host = request.client.host if request.client else "unknown"
    ok, reason = _limiter.check(
        key=f"scrape:{client_host}",
        min_interval_seconds=settings.scrape_trigger_min_interval_seconds,
        max_per_hour=settings.scrape_trigger_max_per_hour,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=reason,
            headers={"Retry-After": str(settings.scrape_trigger_min_interval_seconds)},
        )
