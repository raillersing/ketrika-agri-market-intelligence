"""In-memory rate limiter middleware for Ketrika API (SPECS §23, T6.2)."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from math import ceil, isfinite
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from ketrika.api.shared_rate_limit import PostgresRateLimiter


class InMemoryRateLimiter:
    """Thread-safe in-memory sliding window rate limiter."""

    def __init__(
        self,
        default_limit: int = 60,
        window_seconds: float = 60.0,
        max_clients: int = 10000,
    ) -> None:
        if default_limit < 1 or max_clients < 1:
            raise ValueError("Rate limits and capacity must be positive")
        if not isfinite(window_seconds) or window_seconds <= 0:
            raise ValueError("Window must be finite and positive")
        self.default_limit = default_limit
        self.window_seconds = window_seconds
        self.max_clients = max_clients
        self._lock = threading.Lock()
        self._records: OrderedDict[str, list[float]] = OrderedDict()

    def check(self, key: str, limit: int | None = None) -> tuple[bool, int, int]:
        """Bound state without evicting active clients to grant fresh quotas."""
        max_requests = min(limit or self.default_limit, self.default_limit)
        if max_requests < 1:
            raise ValueError("Rate limit must be positive")

        with self._lock:
            now = time.monotonic()
            cutoff = now - self.window_seconds

            # Entries are ordered by their last accepted request.
            while self._records:
                oldest = next(iter(self._records.values()))
                if oldest[-1] > cutoff:
                    break
                self._records.popitem(last=False)

            if key not in self._records and len(self._records) >= self.max_clients:
                oldest = next(iter(self._records.values()))
                return False, 0, max(1, ceil(oldest[-1] + self.window_seconds - now))

            timestamps = [ts for ts in self._records.get(key, []) if ts > cutoff]
            if len(timestamps) >= max_requests:
                retry_after = max(1, ceil(timestamps[0] + self.window_seconds - now))
                self._records[key] = timestamps
                return False, 0, retry_after

            timestamps.append(now)
            self._records[key] = timestamps
            self._records.move_to_end(key)
            return True, max_requests - len(timestamps), 0

    def reset(self, key: str | None = None) -> None:
        """Reset records for testing."""
        with self._lock:
            if key:
                self._records.pop(key, None)
            else:
                self._records.clear()


# Global in-memory rate limiter instance
rate_limiter = InMemoryRateLimiter(default_limit=60, window_seconds=60.0)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """FastAPI/Starlette middleware enforcing 60 req/min per client key."""

    def __init__(
        self,
        app: Callable[..., Any],
        limiter: InMemoryRateLimiter | PostgresRateLimiter = rate_limiter,
        exempt_paths: set[str] | None = None,
    ) -> None:
        super().__init__(app)
        self.limiter = limiter
        self.exempt_paths = exempt_paths or {
            "/v1/health",
            "/v1/docs",
            "/v1/redoc",
            "/v1/openapi.json",
            "/openapi.json",
        }

    def _extract_client_key(self, request: Request) -> str:
        """Use the ASGI peer identity, not unverified credential headers."""
        client_host = request.client.host if request.client else "unknown"
        return f"ip:{client_host}"

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Check exemption
        if request.url.path in self.exempt_paths:
            return await call_next(request)

        client_key = self._extract_client_key(request)
        try:
            allowed, remaining, retry_after = await run_in_threadpool(
                self.limiter.check, client_key
            )
        except SQLAlchemyError:
            return JSONResponse(
                status_code=503,
                media_type="application/problem+json",
                headers={"Retry-After": "5", "Cache-Control": "no-store"},
                content={
                    "type": "about:blank",
                    "title": "Service Unavailable",
                    "status": 503,
                    "detail": "Request quota service unavailable",
                },
            )

        if not allowed:
            # Return RFC 7807 429 Too Many Requests
            return JSONResponse(
                status_code=429,
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(self.limiter.default_limit),
                    "X-RateLimit-Remaining": "0",
                    "Content-Type": "application/problem+json",
                },
                content={
                    "type": "https://datatracker.ietf.org/doc/html/rfc6585#section-4",
                    "title": "Too Many Requests",
                    "status": 429,
                    "detail": (
                        f"Rate limit of {self.limiter.default_limit} requests "
                        f"per minute exceeded. Try again in {retry_after} seconds."
                    ),
                    "instance": request.url.path,
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(self.limiter.default_limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
