"""Admin Telegram user management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db, record_audit
from app.models import AdminUser, User
from app.models.enums import UserStatus
from app.schemas.admin import Paginated, TelegramUserOut, UserStatusUpdateRequest

router = APIRouter(prefix="/admin/users", tags=["admin-users"])


@router.get("", response_model=Paginated[TelegramUserOut])
async def list_users(
    q: str | None = Query(default=None, max_length=100),
    status_filter: UserStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> Paginated[TelegramUserOut]:
    stmt = select(User)
    count_stmt = select(func.count()).select_from(User)
    if status_filter is not None:
        stmt = stmt.where(User.status == status_filter)
        count_stmt = count_stmt.where(User.status == status_filter)
    if q and q.strip():
        like = f"%{q.strip()}%"
        cond = or_(
            User.username.ilike(like),
            User.first_name.ilike(like),
            User.last_name.ilike(like),
        )
        if q.strip().isdigit():
            cond = or_(cond, User.telegram_id == int(q.strip()))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = await db.scalar(count_stmt) or 0
    rows = list(
        await db.scalars(
            stmt.order_by(User.created_at.desc(), User.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return Paginated(
        items=[TelegramUserOut.model_validate(u) for u in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/{user_id}/status", response_model=TelegramUserOut)
async def update_user_status(
    user_id: int,
    body: UserStatusUpdateRequest,
    request: Request,
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> TelegramUserOut:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    old_status = user.status.value
    user.status = body.status
    user.ban_reason = body.ban_reason if body.status == UserStatus.BANNED else None
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action=f"user.{body.status.value}",
        resource_type="user",
        resource_id=user.id,
        details={"from": old_status, "to": body.status.value, "reason": user.ban_reason},
        request=request,
    )
    return TelegramUserOut.model_validate(user)
