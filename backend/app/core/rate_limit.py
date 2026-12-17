"""
Rate limiter configuration (slowapi, counted in this process's memory).
Apply the `limiter` instance and `@limiter.limit(...)` decorators to routes.

Default limits (per address):
  - General read endpoints:   60/minute
  - Write endpoints (swipes): 120/minute  (user can swipe fast)
  - Auth-adjacent mutations:  20/minute
  - Heavy ML/search routes:   30/minute
"""
import os

from slowapi import Limiter
from slowapi.util import get_remote_address


def client_address(request) -> str:
    """
    Who to count requests against. Never the session ID: a script can invent a
    new one for every request. Vercel sets X-Real-IP itself, so callers can't
    fake it there; anywhere else the header is ignored.
    """
    if os.environ.get("VERCEL"):
        return request.headers.get("X-Real-IP") or get_remote_address(request)
    return get_remote_address(request)


limiter = Limiter(key_func=client_address, default_limits=["200/minute"])
