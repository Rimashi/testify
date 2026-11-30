from __future__ import annotations

import math
import re
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings


# The public dataset is shared. Only authentication and test attempts can
# mutate it over HTTP. New write routes are denied by default in demo mode.
_DEMO_WRITES = (
    ("POST", re.compile(r"/api/auth/(?:login|logout)")),
    ("POST", re.compile(r"/api/tests/[0-9]+/attempts/start")),
    ("PUT", re.compile(r"/api/attempts/[0-9]+/answers/[0-9]+")),
    ("POST", re.compile(r"/api/attempts/[0-9]+/submit")),
)


class DemoModeMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if not get_settings().demo_mode:
            return await call_next(request)
        path = request.url.path.rstrip("/") or "/"
        method = request.method.upper()
        if path == "/admin" or path == "/api/admin" or path.startswith("/api/admin/"):
            return JSONResponse({"detail": "Администрирование отключено в демо"}, status_code=403)
        if path == "/api/yandex" or path.startswith("/api/yandex/"):
            if path == "/api/yandex/status" and method == "GET":
                return JSONResponse({"connected": False})
            return JSONResponse({"detail": "Яндекс Диск отключён в демо"}, status_code=403)
        if method not in {"GET", "HEAD", "OPTIONS"} and not any(
            method == allowed and pattern.fullmatch(path) for allowed, pattern in _DEMO_WRITES
        ):
            return JSONResponse({"detail": "Изменение данных отключено в публичном демо"}, status_code=403)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        settings = get_settings()
        if not settings.security_headers_enabled:
            return response

        csp = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none'"
        )
        csp_header = (
            "Content-Security-Policy-Report-Only"
            if settings.csp_report_only
            else "Content-Security-Policy"
        )
        response.headers[csp_header] = csp
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response


@dataclass(frozen=True)
class RateRule:
    name: str
    method: str
    path: str
    limit: int
    window_seconds: int
    prefix: bool = False

    def matches(self, request: Request) -> bool:
        if request.method.upper() != self.method:
            return False
        return (
            request.url.path.startswith(self.path)
            if self.prefix
            else request.url.path == self.path
        )


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Small fixed-deployment limiter for abuse-prone endpoints.

    Counters live in this process. The default Docker deployment runs one Uvicorn
    process, so this is sufficient without Redis. If the service is later scaled
    to multiple app replicas/workers, move rate limiting to Redis or the reverse
    proxy so all instances share counters.
    """

    def __init__(self, app):
        super().__init__(app)
        settings = get_settings()
        self.enabled = settings.rate_limit_enabled
        self.rules = [
            RateRule(
                "login",
                "POST",
                "/api/auth/login",
                settings.login_rate_limit,
                settings.login_rate_window_seconds,
            ),
            RateRule(
                "register",
                "POST",
                "/api/auth/register",
                settings.register_rate_limit,
                settings.register_rate_window_seconds,
            ),
            RateRule(
                "yandex-sync",
                "POST",
                "/api/yandex/groups/",
                settings.yandex_sync_rate_limit,
                settings.yandex_sync_rate_window_seconds,
                prefix=True,
            ),
        ]
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._requests = 0

    async def dispatch(self, request: Request, call_next):
        if not self.enabled:
            return await call_next(request)
        rule = next((item for item in self.rules if item.matches(request)), None)
        if rule is None:
            return await call_next(request)

        client = request.client.host if request.client else "unknown"
        key = (rule.name, client)
        now = time.monotonic()
        cutoff = now - rule.window_seconds

        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= rule.limit:
                retry_after = max(1, math.ceil(hits[0] + rule.window_seconds - now))
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Слишком много запросов. Попробуйте позже."},
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)
            self._requests += 1
            if self._requests % 500 == 0:
                self._cleanup(now)

        return await call_next(request)

    def _cleanup(self, now: float) -> None:
        # Bound memory use for one-off IPs. Use the largest configured window so
        # live counters are never deleted prematurely.
        max_window = max((rule.window_seconds for rule in self.rules), default=3600)
        cutoff = now - max_window
        stale: list[tuple[str, str]] = []
        for key, hits in self._hits.items():
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if not hits:
                stale.append(key)
        for key in stale:
            self._hits.pop(key, None)
