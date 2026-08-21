"""Authentication and Authorization Middleware for Attendance Compliance Agent.

Validates JWT bearer tokens or internal gateway secret keys for all 38 microservice endpoints.
"""

import os
from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

JWT_SECRET_KEY = os.environ.get(
    "JWT_SECRET_KEY", "default_development_secret_key_32_bytes_long"
)
INTERNAL_SECRET = os.environ.get(
    "COMPLIANCE_INTERNAL_SECRET", "smartclass_compliance_internal_secret_key"
)

EXEMPT_PATHS = {
    "/",
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
}


def decode_jwt_token(token: str) -> dict:
    try:
        import jwt
        return jwt.decode(token, JWT_SECRET_KEY, algorithms=["HS256"])
    except Exception:
        try:
            from jose import jwt as jose_jwt
            return jose_jwt.decode(token, JWT_SECRET_KEY, algorithms=["HS256"])
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token",
            ) from exc


class ComplianceAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # 1. Exempt public endpoints
        if request.url.path in EXEMPT_PATHS or request.method == "OPTIONS":
            return await call_next(request)

        # 2. Check X-Internal-Secret header (from FastAPI Gateway Proxy)
        internal_secret = request.headers.get("X-Internal-Secret")
        if internal_secret and internal_secret == INTERNAL_SECRET:
            user_id = request.headers.get("X-User-Id", "system")
            user_role = request.headers.get("X-User-Role", "superadmin")
            request.state.user = {"id": user_id, "role": user_role}
            return await call_next(request)

        # 3. Check Authorization Bearer token
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1]
            try:
                payload = decode_jwt_token(token)
                sub = payload.get("sub", "")
                role = payload.get("role", "student")
                request.state.user = {"id": sub, "role": role}
                return await call_next(request)
            except HTTPException as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail},
                )

        # 4. Reject unauthenticated access
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Authentication required: Missing or invalid credentials"},
        )
