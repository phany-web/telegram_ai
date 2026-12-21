"""Admin authentication routes (/api/auth/login, /api/auth/me)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db, record_audit
from app.core.security import create_access_token, hash_password, password_needs_rehash, verify_password
from app.models import AdminUser
from app.models.enums import AdminStatus
from app.schemas.admin import AdminUserOut, LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    email = body.email.strip().lower()
    admin = await db.scalar(select(AdminUser).where(AdminUser.email == email))
    if admin is None or not verify_password(body.password, admin.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if admin.status != AdminStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator account is disabled")

    if password_needs_rehash(admin.password_hash):
        admin.password_hash = hash_password(body.password)
    admin.last_login_at = datetime.now(UTC)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="admin.login",
        resource_type="admin_user",
        resource_id=admin.id,
        request=request,
    )

    token = create_access_token(admin.id, admin.role.value)
    return LoginResponse(access_token=token, admin=AdminUserOut.model_validate(admin))


@router.get("/me", response_model=AdminUserOut)
async def me(admin: AdminUser = Depends(get_current_admin)) -> AdminUserOut:
    return AdminUserOut.model_validate(admin)
