"""Admin operations routes: announcements, audit logs, administrators (RBAC), and system settings."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db, record_audit, require_roles
from app.core.logging import get_recent_logs
from app.core.security import hash_password
from app.models import AdminUser, Announcement, AuditLog, SystemSetting, UsageLog
from app.models.enums import AdminRole, AdminStatus, AnnouncementStatus, RequestStatus, RequestType
from app.schemas.admin import (
    AdminCreateRequest,
    AdminUpdateRequest,
    AdminUserOut,
    AnnouncementCreateRequest,
    AnnouncementOut,
    AuditLogOut,
    Paginated,
    SystemLogEntryOut,
    SystemSettingOut,
    SystemSettingUpdateRequest,
    UsageLogOut,
)

router = APIRouter(prefix="/admin", tags=["admin-ops"])
_ADMIN_ROLES = (AdminRole.SUPER_ADMIN, AdminRole.ADMIN)


# --- Announcements ------------------------------------------------------------


@router.get("/announcements", response_model=Paginated[AnnouncementOut])
async def list_announcements(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> Paginated[AnnouncementOut]:
    total = await db.scalar(select(func.count()).select_from(Announcement)) or 0
    rows = list(
        await db.scalars(
            select(Announcement)
            .order_by(Announcement.created_at.desc(), Announcement.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return Paginated(
        items=[AnnouncementOut.model_validate(a) for a in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/announcements", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED)
async def create_announcement(
    body: AnnouncementCreateRequest,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> AnnouncementOut:
    ann = Announcement(
        title=body.title.strip(),
        content=body.content.strip(),
        target_type=body.target_type,
        status=AnnouncementStatus.SCHEDULED if body.scheduled_at else AnnouncementStatus.DRAFT,
        scheduled_at=body.scheduled_at,
        created_by=admin.id,
    )
    db.add(ann)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="announcement.create",
        resource_type="announcement",
        resource_id=ann.id,
        details={"title": ann.title, "status": ann.status.value},
        request=request,
    )
    return AnnouncementOut.model_validate(ann)


@router.post("/announcements/{announcement_id}/cancel", response_model=AnnouncementOut)
async def cancel_announcement(
    announcement_id: int,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> AnnouncementOut:
    ann = await db.get(Announcement, announcement_id)
    if ann is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found")
    ann.status = AnnouncementStatus.CANCELLED
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="announcement.cancel",
        resource_type="announcement",
        resource_id=ann.id,
        request=request,
    )
    return AnnouncementOut.model_validate(ann)


@router.delete("/announcements/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_announcement(
    announcement_id: int,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> None:
    ann = await db.get(Announcement, announcement_id)
    if ann is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found")
    await db.delete(ann)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="announcement.delete",
        resource_type="announcement",
        resource_id=announcement_id,
        request=request,
    )


# --- Audit Logs ---------------------------------------------------------------


@router.get("/audit-logs", response_model=Paginated[AuditLogOut])
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> Paginated[AuditLogOut]:
    total = await db.scalar(select(func.count()).select_from(AuditLog)) or 0
    rows = (
        await db.execute(
            select(AuditLog, AdminUser.email)
            .outerjoin(AdminUser, AuditLog.admin_id == AdminUser.id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        AuditLogOut(
            id=log.id,
            admin_id=log.admin_id,
            admin_email=email,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=log.resource_id,
            details=log.details,
            ip_address=log.ip_address,
            created_at=log.created_at,
        )
        for log, email in rows
    ]
    return Paginated(items=items, total=total, page=page, page_size=page_size)


# --- Administrators (super_admin only) ----------------------------------------


@router.get("/admins", response_model=list[AdminUserOut])
async def list_admins(
    _: AdminUser = Depends(require_roles(AdminRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[AdminUserOut]:
    rows = list(await db.scalars(select(AdminUser).order_by(AdminUser.id.asc())))
    return [AdminUserOut.model_validate(a) for a in rows]


@router.post("/admins", response_model=AdminUserOut, status_code=status.HTTP_201_CREATED)
async def create_admin(
    body: AdminCreateRequest,
    request: Request,
    admin: AdminUser = Depends(require_roles(AdminRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AdminUserOut:
    email = body.email.strip().lower()
    existing = await db.scalar(select(AdminUser).where(AdminUser.email == email))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Admin email already exists")

    new_admin = AdminUser(
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        role=body.role,
        status=AdminStatus.ACTIVE,
    )
    db.add(new_admin)
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="admin.create",
        resource_type="admin_user",
        resource_id=new_admin.id,
        details={"email": new_admin.email, "role": new_admin.role.value},
        request=request,
    )
    return AdminUserOut.model_validate(new_admin)


@router.patch("/admins/{target_id}", response_model=AdminUserOut)
async def update_admin(
    target_id: int,
    body: AdminUpdateRequest,
    request: Request,
    admin: AdminUser = Depends(require_roles(AdminRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AdminUserOut:
    target = await db.get(AdminUser, target_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Administrator not found")
    if target.id == admin.id and body.status == AdminStatus.DISABLED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot disable your own account"
        )

    changes: dict[str, object] = {}
    if body.name is not None:
        target.name = body.name.strip()
        changes["name"] = target.name
    if body.role is not None:
        target.role = body.role
        changes["role"] = body.role.value
    if body.status is not None:
        target.status = body.status
        changes["status"] = body.status.value
    if body.password is not None:
        target.password_hash = hash_password(body.password)
        changes["password_reset"] = True

    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="admin.update",
        resource_type="admin_user",
        resource_id=target.id,
        details=changes,
        request=request,
    )
    return AdminUserOut.model_validate(target)


# --- System Settings ----------------------------------------------------------


@router.get("/settings", response_model=list[SystemSettingOut])
async def list_system_settings(
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> list[SystemSettingOut]:
    rows = list(await db.scalars(select(SystemSetting).order_by(SystemSetting.setting_key.asc())))
    return [SystemSettingOut.model_validate(s) for s in rows]


@router.put("/settings/{setting_key}", response_model=SystemSettingOut)
async def upsert_system_setting(
    setting_key: str,
    body: SystemSettingUpdateRequest,
    request: Request,
    admin: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> SystemSettingOut:
    key = setting_key.strip()
    if not key or len(key) > 100:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid setting key")

    row = await db.scalar(select(SystemSetting).where(SystemSetting.setting_key == key))
    if row is None:
        row = SystemSetting(setting_key=key, setting_value=body.setting_value, description=body.description)
        db.add(row)
    else:
        row.setting_value = body.setting_value
        if body.description is not None:
            row.description = body.description
    await db.flush()
    await record_audit(
        db,
        admin=admin,
        action="setting.upsert",
        resource_type="system_setting",
        resource_id=key,
        details={"value": body.setting_value},
        request=request,
    )
    return SystemSettingOut.model_validate(row)


# --- System Logs & Usage Logs -------------------------------------------------


@router.get("/system-logs", response_model=list[SystemLogEntryOut])
async def list_system_logs(
    level: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=100, ge=1, le=500),
    _: AdminUser = Depends(require_roles(*_ADMIN_ROLES)),
) -> list[SystemLogEntryOut]:
    return [SystemLogEntryOut(**entry) for entry in get_recent_logs(level=level, limit=limit)]


@router.get("/usage-logs", response_model=Paginated[UsageLogOut])
async def list_usage_logs(
    status_filter: RequestStatus | None = Query(default=None, alias="status"),
    request_type: RequestType | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> Paginated[UsageLogOut]:
    stmt = select(UsageLog)
    count_stmt = select(func.count()).select_from(UsageLog)
    if status_filter is not None:
        stmt = stmt.where(UsageLog.status == status_filter)
        count_stmt = count_stmt.where(UsageLog.status == status_filter)
    if request_type is not None:
        stmt = stmt.where(UsageLog.request_type == request_type)
        count_stmt = count_stmt.where(UsageLog.request_type == request_type)

    total = await db.scalar(count_stmt) or 0
    rows = list(
        await db.scalars(
            stmt.order_by(UsageLog.created_at.desc(), UsageLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return Paginated(
        items=[UsageLogOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
