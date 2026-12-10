"""API key authentication and configurable sliding-window rate limiting."""

from collections import defaultdict, deque
import threading
import time

from fastapi import Depends, Header, HTTPException, Request, status

from app.config import Settings, get_settings


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter per client key/IP."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        """Clear all recorded hits (useful for isolated tests)."""
        with self._lock:
            self._hits.clear()

    def check(self, client_id: str, max_requests: int | None = None, detail: str = "Rate limit exceeded.") -> None:
        """Raise 429 if client_id exceeded max_requests within window_seconds."""
        limit = max_requests if max_requests is not None else self.max_requests
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[client_id]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail,
                )
            q.append(now)


auth_rate_limiter = SlidingWindowRateLimiter(max_requests=120, window_seconds=60)
ai_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60)


def require_operator(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_settings),
) -> str:
    """Validate X-API-Key and return the authenticated operator actor identity."""
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header for authenticated operation.",
        )
    operator_map = settings.get_operator_map()
    actor = operator_map.get(x_api_key)
    if not actor:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid X-API-Key.",
        )
    return actor


def enforce_auth_rate_limit(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Apply configurable sliding-window rate limiting on auth endpoints."""
    client_ip = request.client.host if request.client else "unknown"
    api_key = request.headers.get("X-API-Key", "")
    auth_rate_limiter.check(
        f"auth:{client_ip}:{api_key[:8]}",
        max_requests=settings.auth_rate_limit_per_minute,
        detail="Authentication rate limit exceeded. Please retry shortly.",
    )


def enforce_ai_rate_limit(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Apply configurable sliding-window rate limiting on AI endpoints."""
    client_ip = request.client.host if request.client else "unknown"
    api_key = request.headers.get("X-API-Key", "")
    ai_rate_limiter.check(
        f"ai:{client_ip}:{api_key[:8]}",
        max_requests=settings.ai_rate_limit_per_minute,
        detail="AI rate limit exceeded. Please retry shortly.",
    )
