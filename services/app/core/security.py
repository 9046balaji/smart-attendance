"""
SmartClass v2.1 — Authentication & Authorization module.

Implements:
    - JWT access-token generation and validation (PyJWT + Argon2id)
    - Role-based access control (RBAC): superadmin, admin, faculty, viewer
    - FastAPI dependency helpers: get_current_user, require_role
    - Password hashing utilities (pwdlib / Argon2id)
    - Edge API-key verification (SHA-256 pre-shared keys)
    - Audit-log helper for recording authenticated actions

Ref: docs/10_AUTH_SECURITY_HARDENING.md
"""

import hashlib
import hmac
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from app.core.config import settings
from app.core.database import get_db
from app.core.runtime import get_redis
from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# ── Constants ────────────────────────────────────────────────────────────────

pwd_context = PasswordHash.recommended()  # Argon2id
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
ALGORITHM = settings.JWT_ALGORITHM
logger = logging.getLogger(__name__)


# ── Password helpers ─────────────────────────────────────────────────────────


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


# ── JWT helpers ──────────────────────────────────────────────────────────────


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    payload = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload.update(
        {
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "jti": secrets.token_hex(16),
            "type": "access",
        }
    )
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(data: dict) -> str:
    payload = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    payload.update(
        {
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "jti": secrets.token_hex(16),
            "type": "refresh",
        }
    )
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


def get_jti_remaining_ttl(payload: dict) -> int:
    """Return remaining token lifetime in seconds (minimum 1)."""
    exp_val = payload.get("exp")
    if exp_val is None:
        return 1

    if isinstance(exp_val, datetime):
        exp_dt = exp_val if exp_val.tzinfo else exp_val.replace(tzinfo=timezone.utc)
    else:
        exp_dt = datetime.fromtimestamp(int(exp_val), tz=timezone.utc)

    now = datetime.now(timezone.utc)
    remaining = int((exp_dt - now).total_seconds())
    return remaining if remaining > 0 else 1


async def blacklist_token(jti: str, ttl_seconds: int) -> None:
    """Store JWT JTI in Redis blacklist until token expiry."""
    redis = await get_redis()
    await redis.setex(f"jwt:blacklist:{jti}", max(1, int(ttl_seconds)), "1")


async def is_token_blacklisted(jti: str) -> bool:
    """Return True if a JWT JTI is blacklisted; fail closed if Redis is unavailable."""
    try:
        redis = await get_redis()
        return bool(await redis.exists(f"jwt:blacklist:{jti}"))
    except Exception as exc:
        logger.warning("JWT blacklist Redis check failed: %s", exc)
        return True


# ── User dependencies ────────────────────────────────────────────────────────


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
):
    """Decode JWT and return the authenticated user row."""
    payload = decode_token(token)
    if payload.get("type") == "refresh":
        raise HTTPException(status_code=401, detail="Use /auth/refresh")

    jti: str | None = payload.get("jti")
    if jti and await is_token_blacklisted(jti):
        raise HTTPException(status_code=401, detail="Token revoked")

    username: str | None = payload.get("sub")
    if not username:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    result = await db.execute(
        text(
            """
            SELECT id, username, email, full_name, hashed_pwd,
                   role, department, is_active, created_at
            FROM users WHERE username = :username
        """
        ),
        {"username": username},
    )
    user = result.mappings().first()
    if not user or not user["is_active"]:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


def require_role(*roles: str):
    """Dependency factory for role-based access control."""

    async def _check(current_user=Depends(get_current_user)):
        if current_user["role"] != "superadmin" and current_user["role"] not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"Required role: {', '.join(roles)}",
            )
        return current_user

    return _check


async def enforce_department_scope(current_user, requested_dept: str):
    """Raise 403 if a faculty/viewer user requests data outside their department."""
    if current_user["role"] in ("superadmin", "admin"):
        return  # unrestricted
    if current_user["department"] and current_user["department"] != requested_dept:
        raise HTTPException(
            status_code=403,
            detail="Access restricted to your department only",
        )


# ── Edge API-key verification ────────────────────────────────────────────────


async def verify_edge_api_key(
    api_key: str | None = Security(api_key_header),
    db: AsyncSession = Depends(get_db),
):
    """Validate X-API-Key header for edge node requests."""
    if not api_key:
        raise HTTPException(status_code=401, detail="API key required")

    key_hash = hashlib.sha256(api_key.encode()).hexdigest()
    result = await db.execute(
        text(
            """
            SELECT id, device_id, api_key, expires_at
            FROM edge_api_keys
            WHERE api_key = :key_hash AND is_active = TRUE
        """
        ),
        {"key_hash": key_hash},
    )
    edge_key = result.mappings().first()
    if not edge_key:
        raise HTTPException(status_code=401, detail="Invalid API key")

    if edge_key["expires_at"] and edge_key["expires_at"] < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="API key expired")

    # Update last_used timestamp
    await db.execute(
        text("UPDATE edge_api_keys SET last_used = :now WHERE id = :kid"),
        {"now": datetime.now(timezone.utc), "kid": edge_key["id"]},
    )
    await db.commit()
    return edge_key


def canonical_event_payload(payload: dict) -> bytes:
    """Canonical JSON bytes used for event HMAC signing and verification."""
    signed_fields = {
        k: v for k, v in payload.items() if k not in {"edge_signature", "edge_sig_algo"}
    }
    return json.dumps(
        signed_fields,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def compute_event_signature(payload: dict, key_material: str) -> str:
    """Return lowercase hex HMAC-SHA256 signature for an attendance payload."""
    msg = canonical_event_payload(payload)
    return hmac.new(key_material.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_event_signature(payload: dict, key_material: str, signature: str) -> bool:
    if not signature:
        return False
    expected = compute_event_signature(payload, key_material)
    return hmac.compare_digest(expected, signature.lower())


# ── Audit log ────────────────────────────────────────────────────────────────


async def write_audit_log(
    db: AsyncSession,
    user_id,
    action: str,
    resource: str,
    resource_id=None,
    details: dict | None = None,
    request: Request | None = None,
):
    """Record an action in the audit_log table."""
    ip = request.client.host if request and request.client else None
    ua = request.headers.get("user-agent") if request else None
    await db.execute(
        text(
            """
            INSERT INTO audit_log (user_id, action, resource, resource_id,
                                   details, ip_address, user_agent)
            VALUES (:user_id, :action, :resource, :resource_id,
                    CAST(:details AS jsonb), CAST(:ip AS inet), :ua)
        """
        ),
        {
            "user_id": user_id,
            "action": action,
            "resource": resource,
            "resource_id": str(resource_id) if resource_id else None,
            "details": __import__("json").dumps(details) if details else None,
            "ip": ip,
            "ua": ua,
        },
    )


def derive_session_ble_key(session_id: str) -> str:
    """Derive a 16-byte (32 hex characters) session-specific BLE encryption key."""
    import hashlib
    import hmac
    h = hmac.new(settings.JWT_SECRET_KEY.encode("utf-8"), session_id.encode("utf-8"), hashlib.sha256)
    return h.hexdigest()[:32]

