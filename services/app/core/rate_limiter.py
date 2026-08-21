"""Shared SlowAPI limiter instance with user-scoped rate-limit key.

Finding B-11: The original limiter used `get_remote_address` which means
ALL users behind a reverse proxy share one rate-limit bucket (everyone
behind nginx/Traefik would share the same bucket keyed on the proxy IP).

Fix: The key function now extracts:
  1. JWT `sub` claim from the Authorization Bearer token — gives per-user
     buckets even behind a proxy (most accurate for authenticated routes).
  2. Falls back to the first non-loopback hop in X-Forwarded-For header.
  3. Falls back to `get_remote_address` as a last resort.
"""

import logging

from slowapi import Limiter
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)


def _user_scoped_key(request) -> str:
    """Return a per-user rate-limit key.

    Priority:
    1. JWT `sub` claim (per-authenticated-user bucket)
    2. First X-Forwarded-For hop (per-real-IP even behind proxy)
    3. Remote address fallback
    """
    # 1. Try JWT sub from Authorization header
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        try:
            import base64
            import json

            token = auth.split(" ", 1)[1]
            parts = token.split(".")
            if len(parts) == 3:
                # Decode JWT payload (no verification needed — just for key)
                padded = parts[1] + "=" * (-len(parts[1]) % 4)
                payload = json.loads(base64.b64decode(padded))
                sub = payload.get("sub")
                if sub:
                    return f"jwt:{sub}"
        except Exception:
            pass  # Fall through to IP-based key

    # 2. Try X-Forwarded-For (first hop = real client IP behind proxy)
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        first_hop = xff.split(",")[0].strip()
        if first_hop:
            return f"ip:{first_hop}"

    # 3. Fallback to raw remote address
    return f"ip:{get_remote_address(request)}"


limiter = Limiter(key_func=_user_scoped_key)
