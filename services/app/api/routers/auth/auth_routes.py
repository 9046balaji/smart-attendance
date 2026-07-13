from uuid import UUID

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limiter import limiter
from app.core.security import (
    blacklist_token,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    get_jti_remaining_ttl,
    hash_password,
    is_token_blacklisted,
    require_role,
    verify_password,
    write_audit_log,
)
from app.models.schemas import (
    ChangePassword,
    Token,
    TokenRefresh,
    UserCreate,
    UserOut,
    UserUpdate,
)
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Auth"])


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


@router.post("/auth/token", response_model=Token)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
async def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """Authenticate user and return JWT tokens."""
    result = await db.execute(
        text(
            "SELECT id, username, hashed_pwd, role, department, is_active FROM users WHERE username = :u"
        ),
        {"u": form.username},
    )
    user = result.mappings().first()
    if not user:
        # Dummy verification to prevent timing side-channel attacks
        hash_password(form.password)
        raise HTTPException(status_code=401, detail="Invalid username or password")
        
    if not user["is_active"] or not verify_password(form.password, user["hashed_pwd"]):
        await write_audit_log(
            db, user["id"], "login_failed", "auth", request=request
        )
        await db.commit()
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token_data = {
        "sub": user["username"],
        "role": user["role"],
        "dept": user["department"],
    }
    access = create_access_token(token_data)
    refresh = create_refresh_token(token_data)
    await write_audit_log(db, user["id"], "login", "auth", request=request)
    await db.commit()
    return Token(access_token=access, refresh_token=refresh)


@router.post("/auth/refresh", response_model=Token)
async def refresh_token(body: TokenRefresh, db: AsyncSession = Depends(get_db)):
    """Issue a new access token using a valid refresh token."""
    payload = decode_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    old_refresh_jti = payload.get("jti")
    if old_refresh_jti and await is_token_blacklisted(old_refresh_jti):
        raise HTTPException(status_code=401, detail="Refresh token revoked")
        
    if old_refresh_jti:
        await blacklist_token(old_refresh_jti, get_jti_remaining_ttl(payload))

    username = payload.get("sub") or ""
    if username.startswith("student:"):
        student_id = username.split("student:", 1)[1]
        result = await db.execute(
            text(
                "SELECT id, name, department, is_active FROM students WHERE id = :sid"
            ),
            {"sid": student_id},
        )
        student = result.mappings().first()
        if not student or not student["is_active"]:
            raise HTTPException(status_code=401, detail="Student not found or inactive")
        
        token_data = {
            "sub": f"student:{student['id']}",
            "role": "student",
            "dept": student["department"],
        }
    else:
        result = await db.execute(
            text(
                "SELECT id, username, role, department, is_active FROM users WHERE username = :u"
            ),
            {"u": username},
        )
        user = result.mappings().first()
        if not user or not user["is_active"]:
            raise HTTPException(status_code=401, detail="User not found or inactive")
        
        token_data = {
            "sub": user["username"],
            "role": user["role"],
            "dept": user["department"],
        }
        
    access = create_access_token(token_data)
    refresh = create_refresh_token(token_data)
    return Token(access_token=access, refresh_token=refresh)


@router.post("/auth/logout")
async def logout(
    request: Request,
    body: LogoutRequest | None = None,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Revoke the current access token and optionally a refresh token."""
    authz = request.headers.get("authorization") or ""
    scheme, _, token = authz.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Missing bearer token")

    access_payload = decode_token(token)
    access_jti = access_payload.get("jti")
    if access_jti:
        await blacklist_token(access_jti, get_jti_remaining_ttl(access_payload))

    refresh_revoked = False
    if body and body.refresh_token:
        refresh_payload = decode_token(body.refresh_token)
        if refresh_payload.get("type") == "refresh":
            refresh_jti = refresh_payload.get("jti")
            if refresh_jti:
                await blacklist_token(
                    refresh_jti, get_jti_remaining_ttl(refresh_payload)
                )
                refresh_revoked = True

    await write_audit_log(
        db=db,
        user_id=current_user["id"],
        action="logout",
        resource="auth",
        details={"refresh_revoked": refresh_revoked},
        request=request,
    )
    await db.commit()

    return {"status": "logged_out", "refresh_revoked": refresh_revoked}


@router.get("/auth/me", response_model=UserOut)
async def get_me(current_user=Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    return UserOut(
        id=current_user["id"],
        username=current_user["username"],
        email=current_user["email"],
        full_name=current_user["full_name"],
        role=current_user["role"],
        department=current_user["department"],
        is_active=current_user["is_active"],
        created_at=current_user["created_at"],
    )


@router.post("/auth/users", response_model=UserOut, status_code=201)
async def create_user(
    body: UserCreate,
    request: Request,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Create a new user (superadmin only)."""
    hashed = hash_password(body.password)
    try:
        result = await db.execute(
            text(
                """
                INSERT INTO users (username, email, full_name, hashed_pwd, role, department)
                VALUES (:username, :email, :full_name, :hashed_pwd, :role, :dept)
                RETURNING id, username, email, full_name, role, department, is_active, created_at
                """
            ),
            {
                "username": body.username,
                "email": body.email,
                "full_name": body.full_name,
                "hashed_pwd": hashed,
                "role": body.role,
                "dept": body.department,
            },
        )
        row = result.mappings().first()
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Username or email already exists")

    await write_audit_log(
        db,
        current_user["id"],
        "user_create",
        "users",
        resource_id=row["id"],
        details={"username": body.username, "role": body.role},
        request=request,
    )
    await db.commit()
    return UserOut(**dict(row))


@router.get("/auth/users", response_model=list[UserOut])
async def list_users(
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """List all users (superadmin only)."""
    result = await db.execute(
        text(
            "SELECT id, username, email, full_name, role, department, is_active, created_at FROM users ORDER BY created_at"
        )
    )
    return [UserOut(**dict(r)) for r in result.mappings().all()]


@router.put("/auth/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: UUID,
    body: UserUpdate,
    request: Request,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Update a user's role, department, or active status (superadmin only)."""
    sets: list[str] = ["updated_at = NOW()"]
    params: dict = {"uid": user_id}
    if body.role is not None:
        sets.append("role = :role")
        params["role"] = body.role
    if body.department is not None:
        sets.append("department = :dept")
        params["dept"] = body.department
    if body.is_active is not None:
        sets.append("is_active = :active")
        params["active"] = body.is_active

    result = await db.execute(
        text(
            f"""
            UPDATE users SET {", ".join(sets)}
            WHERE id = :uid
            RETURNING id, username, email, full_name, role, department, is_active, created_at
            """
        ),
        params,
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "user_update",
        "users",
        resource_id=user_id,
        details=body.model_dump(exclude_none=True),
        request=request,
    )
    await db.commit()
    return UserOut(**dict(row))


@router.post("/auth/change-password")
async def change_password(
    body: ChangePassword,
    request: Request,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Change the current user's password."""
    if not verify_password(body.current_password, current_user["hashed_pwd"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    new_hash = hash_password(body.new_password)
    await db.execute(
        text("UPDATE users SET hashed_pwd = :pwd, updated_at = NOW() WHERE id = :uid"),
        {"pwd": new_hash, "uid": current_user["id"]},
    )
    await db.commit()
    await write_audit_log(
        db,
        current_user["id"],
        "password_change",
        "users",
        resource_id=current_user["id"],
        request=request,
    )
    await db.commit()
    return {"status": "password_changed"}
