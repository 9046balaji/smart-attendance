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
from collections.abc import Mapping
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


def decode_token(token: str, expected_type: str | None = None) -> dict:
    """Verify a JWT and return its claims.

    ``expected_type`` pins the token to ``"access"`` or ``"refresh"`` so an
    access token can never be redeemed at a refresh endpoint and a long-lived
    refresh token can never be presented as a session credential.
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    if expected_type is not None and payload.get("type") != expected_type:
        raise HTTPException(
            status_code=401, detail=f"Expected a {expected_type} token"
        )
    return payload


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


# ── Roles ────────────────────────────────────────────────────────────────────

ROLE_SUPERADMIN = "superadmin"
ROLE_ADMIN = "admin"
ROLE_FACULTY = "faculty"
ROLE_VIEWER = "viewer"
ROLE_STUDENT = "student"

#: Roles that are provisioned in the ``users`` table.
STAFF_ROLES: frozenset[str] = frozenset(
    {ROLE_SUPERADMIN, ROLE_ADMIN, ROLE_FACULTY, ROLE_VIEWER}
)
#: Every role a principal may carry: staff roles plus the student-portal role.
ALL_ROLES: frozenset[str] = STAFF_ROLES | {ROLE_STUDENT}

#: Role names used in route decorators that are not real ``users.role`` values.
#: They are normalised so a decorator keeps its intent instead of silently
#: matching nobody. Unknown names raise at import time in ``require_role``.
ROLE_ALIASES: dict[str, str] = {
    "hod": ROLE_ADMIN,
    "principal": ROLE_SUPERADMIN,
    "condonation_committee": ROLE_ADMIN,
}

#: Prefix marking a JWT subject as belonging to the student portal.
STUDENT_SUBJECT_PREFIX = "student:"


def normalize_role(role: str) -> str:
    """Map a declared role name onto a canonical role."""
    return ROLE_ALIASES.get(role, role)


class Principal:
    """An authenticated caller: either a staff user or a portal student.

    Wraps the underlying database row and keeps mapping-style access so route
    handlers that already do ``current_user["id"]`` keep working unchanged.
    """

    __slots__ = ("kind", "subject", "role", "department", "record", "jti")

    def __init__(
        self,
        kind: str,
        subject: str,
        role: str,
        department: str | None,
        record: Mapping,
        jti: str | None,
    ):
        self.kind = kind
        self.subject = subject
        self.role = role
        self.department = department
        self.record = record
        self.jti = jti

    @property
    def id(self):
        return self.record["id"]

    @property
    def is_staff(self) -> bool:
        return self.kind == "staff"

    @property
    def is_student(self) -> bool:
        return self.kind == "student"

    #: Fields answered from the principal itself when the backing row has no
    #: such column. A student row has no ``role``, but callers legitimately ask
    #: for ``current_user["role"]`` regardless of which kind of caller it is.
    _DERIVED = ("role", "department", "subject", "kind")

    def __getitem__(self, key):
        if key in self.record:
            return self.record[key]
        if key in self._DERIVED:
            return getattr(self, key)
        raise KeyError(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key) -> bool:
        return key in self.record or key in self._DERIVED

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return f"Principal(kind={self.kind!r}, subject={self.subject!r}, role={self.role!r})"


# ── Token to principal resolution ────────────────────────────────────────────


async def _validated_access_payload(token: str) -> dict:
    """Decode an access token and enforce its type, claims and revocation."""
    payload = decode_token(token, expected_type="access")

    jti: str | None = payload.get("jti")
    if not jti:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    if await is_token_blacklisted(jti):
        raise HTTPException(status_code=401, detail="Token revoked")

    return payload


async def _load_staff(db: AsyncSession, username: str) -> Mapping:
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
    if user["role"] not in STAFF_ROLES:
        # An unrecognised stored role must never be granted access.
        logger.error(
            "Blocking user %s: role %r is not a known staff role", username, user["role"]
        )
        raise HTTPException(status_code=403, detail="Role not permitted")
    return user


async def _load_student(db: AsyncSession, student_id: str) -> Mapping:
    result = await db.execute(
        text(
            """
            SELECT id, name, department, year, section, dob,
                   is_active, password_hash
            FROM students WHERE id = :sid
        """
        ),
        {"sid": student_id},
    )
    student = result.mappings().first()
    if not student or not student["is_active"]:
        raise HTTPException(status_code=401, detail="Student not found or inactive")
    return student


async def get_current_principal(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> Principal:
    """Resolve any valid access token into a :class:`Principal`.

    The effective role is always re-read from the database. The ``role`` claim
    inside the token only selects which table to read and is rejected when it
    disagrees with stored state, so a tampered claim cannot escalate.
    """
    payload = await _validated_access_payload(token)

    subject = str(payload.get("sub") or "")
    if not subject:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    claimed_role = payload.get("role")

    if subject.startswith(STUDENT_SUBJECT_PREFIX):
        student_id = subject[len(STUDENT_SUBJECT_PREFIX) :]
        if not student_id or claimed_role != ROLE_STUDENT:
            raise HTTPException(status_code=401, detail="Invalid token payload")
        student = await _load_student(db, student_id)
        return Principal(
            kind="student",
            subject=student["id"],
            role=ROLE_STUDENT,
            department=student["department"],
            record=student,
            jti=payload.get("jti"),
        )

    user = await _load_staff(db, subject)
    if claimed_role is not None and normalize_role(str(claimed_role)) != user["role"]:
        # The signed role no longer matches stored state (e.g. the user was
        # demoted); force re-authentication rather than trusting either value.
        raise HTTPException(
            status_code=401, detail="Token role is stale; sign in again"
        )
    return Principal(
        kind="staff",
        subject=user["username"],
        role=user["role"],
        department=user["department"],
        record=user,
        jti=payload.get("jti"),
    )


# ── User dependencies ────────────────────────────────────────────────────────


async def get_current_user(principal: Principal = Depends(get_current_principal)):
    """Return the authenticated **staff** user row.

    Student tokens are rejected: staff endpoints must never accept a portal
    session.
    """
    if not principal.is_staff:
        raise HTTPException(status_code=403, detail="Staff access required")
    return principal.record


async def get_current_student(principal: Principal = Depends(get_current_principal)):
    """Return the authenticated **student** row for student-portal endpoints."""
    if not principal.is_student:
        raise HTTPException(status_code=403, detail="Student access required")
    return principal.record


def require_role(*roles: str):
    """Dependency factory for role-based access control.

    ``superadmin`` is always allowed. Student tokens are accepted only when
    ``"student"`` is named explicitly; every other caller must carry a role in
    the allow-list, with no implicit fallthrough.
    """
    if not roles:
        raise ValueError("require_role() needs at least one role")

    unknown = {r for r in roles if r not in ALL_ROLES and r not in ROLE_ALIASES}
    if unknown:
        raise ValueError(
            f"require_role() got unknown role(s): {sorted(unknown)}. "
            f"Valid roles: {sorted(ALL_ROLES)}; aliases: {sorted(ROLE_ALIASES)}"
        )

    allowed = {normalize_role(r) for r in roles} | {ROLE_SUPERADMIN}

    if ROLE_STUDENT in allowed:
        # Mixed staff/student route: resolve through the shared principal so a
        # portal session can reach it.
        async def _check_any(principal: Principal = Depends(get_current_principal)):
            if principal.role not in allowed:
                raise HTTPException(
                    status_code=403,
                    detail=f"Required role: {', '.join(sorted(allowed))}",
                )
            return principal

        return _check_any

    # Staff-only route. Depending on get_current_user keeps that dependency the
    # single seam for staff auth (and the one place tests override), and it
    # already rejects student tokens before any role check runs.
    async def _check_staff(current_user=Depends(get_current_user)):
        role = normalize_role(str(current_user["role"]))
        if role not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Required role: {', '.join(sorted(allowed))}",
            )
        return current_user

    return _check_staff


async def enforce_department_scope(current_user, requested_dept: str):
    """Raise 403 if a user requests data outside the department they own.

    Fails closed: a faculty/viewer account with no department set is scoped to
    nothing rather than to everything.
    """
    role = current_user["role"]
    if role in (ROLE_SUPERADMIN, ROLE_ADMIN):
        return  # unrestricted

    user_dept = current_user["department"]
    if not user_dept:
        raise HTTPException(
            status_code=403, detail="No department assigned to this account"
        )
    if requested_dept and user_dept != requested_dept:
        raise HTTPException(
            status_code=403, detail="Access restricted to your department only"
        )


# ── Brute-force throttling ───────────────────────────────────────────────────

LOGIN_MAX_ATTEMPTS = 8
LOGIN_LOCKOUT_SECONDS = 300


def _attempt_key(scope: str, identity: str, request: Request | None) -> str:
    ip = request.client.host if request and request.client else "unknown"
    return f"auth:fail:{scope}:{identity.lower()}:{ip}"


async def assert_not_locked_out(
    scope: str, identity: str, request: Request | None = None
) -> None:
    """Raise 429 once an identity/IP pair exceeds the failed-attempt budget."""
    try:
        redis = await get_redis()
        attempts = await redis.get(_attempt_key(scope, identity, request))
    except Exception as exc:  # Redis down: the SlowAPI rate limit still applies
        logger.warning("Login lockout check unavailable: %s", exc)
        return
    if attempts and int(attempts) >= LOGIN_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=429, detail="Too many failed attempts. Try again later."
        )


async def record_login_failure(
    scope: str, identity: str, request: Request | None = None
) -> None:
    """Count a failed authentication against the identity/IP pair."""
    try:
        redis = await get_redis()
        key = _attempt_key(scope, identity, request)
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, LOGIN_LOCKOUT_SECONDS)
    except Exception as exc:
        logger.warning("Could not record login failure: %s", exc)


async def clear_login_failures(
    scope: str, identity: str, request: Request | None = None
) -> None:
    """Reset the failed-attempt counter after a successful sign-in."""
    try:
        redis = await get_redis()
        await redis.delete(_attempt_key(scope, identity, request))
    except Exception as exc:
        logger.warning("Could not clear login failures: %s", exc)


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

