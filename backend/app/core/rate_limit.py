"""
Rate limiter configuration (slowapi + Redis).
Apply the `limiter` instance and `@limiter.limit(...)` decorators to routes.

Default limits (per IP or session):
  - General read endpoints:   60/minute
  - Write endpoints (swipes): 120/minute  (user can swipe fast)
  - Auth-adjacent mutations:  20/minute
  - Heavy ML/search routes:   30/minute
"""
from slowapi import Limiter
from slowapi.util import get_remote_address


def _get_identifier(request) -> str:
    """
    Use X-Session-ID header as the rate-limit key so anonymous users
    are bucketed by session rather than IP (useful behind a proxy).
    Falls back to client IP.
    """
    return request.headers.get("X-Session-ID") or get_remote_address(request)


limiter = Limiter(key_func=_get_identifier, default_limits=["200/minute"])
