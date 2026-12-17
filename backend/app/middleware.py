"""ASGI security middleware: per-IP rate limiting and privacy headers."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from . import config


class RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
        self._last_prune = time.monotonic()

    def check(self, key: Tuple[str, str], limit: int, window: float = 60.0) -> Tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            bucket = self._events[key]
            cutoff = now - window
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry = max(1, int(window - (now - bucket[0])) + 1)
                return False, retry
            bucket.append(now)
            if now - self._last_prune > 300:
                self._last_prune = now
                stale = [k for k, v in self._events.items() if not v or v[-1] <= now - 600]
                for stale_key in stale:
                    self._events.pop(stale_key, None)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


limiter = RateLimiter()


def _scope(method: str, path: str) -> str:
    if path.startswith("/api/uploads"):
        return "upload"
    if path.startswith("/api/jobs") and method == "POST" and (path == "/api/jobs" or path.endswith("/cancel")):
        return "job"
    return "api"


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if not path.startswith("/api/"):
            response = await call_next(request)
            return response

        client = request.client.host if request.client else "unknown"
        if config.TRUST_PROXY:
            forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            if forwarded:
                client = forwarded
        scope = _scope(request.method, path)
        limit = {
            "upload": config.RATE_LIMIT_UPLOAD,
            "job": config.RATE_LIMIT_JOBS,
            "api": config.RATE_LIMIT_API,
        }[scope]
        allowed, retry = limiter.check((client, scope), limit)
        if not allowed:
            response = JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "Too many requests. Wait a moment and try again.",
                    }
                },
            )
            response.headers["Retry-After"] = str(retry)
        else:
            response = await call_next(request)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response
