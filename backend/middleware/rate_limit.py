"""Limits how often one sender may post readings."""

import threading
import time
from collections import deque

from fastapi import HTTPException, Request

from backend.config import settings


class RateLimiter:
    """Sliding one-minute window for each client address, kept in memory."""

    def __init__(self, max_per_minute: int, max_clients: int = 10000):
        self.max_per_minute, self.max_clients = max_per_minute, max_clients
        self._seen: dict[str, deque] = {}
        self._lock = threading.Lock()

    def retry_after(self, client: str, now: float | None = None) -> int:
        """0 when the request is allowed, otherwise the seconds to wait."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if client not in self._seen and len(self._seen) >= self.max_clients:
                self._seen = {c: q for c, q in self._seen.items() if q and now - q[-1] < 60}
            times = self._seen.setdefault(client, deque())
            while times and now - times[0] >= 60:
                times.popleft()
            if len(times) >= self.max_per_minute:
                return max(1, round(60 - (now - times[0])))
            times.append(now)
            return 0


rate_limiter = RateLimiter(settings.INGEST_MAX_PER_MINUTE)


def limit_ingestion(request: Request):
    wait = rate_limiter.retry_after(request.client.host if request.client else "unknown")
    if wait:
        raise HTTPException(429, "Too many readings from this address.", headers={"Retry-After": str(wait)})
