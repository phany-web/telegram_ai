"""Dashboard administrators and the audit trail of their actions."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, CreatedAtMixin, IdMixin, TimestampMixin
from app.models.enums import AdminRole, AdminStatus, db_enum


class AdminUser(IdMixin, TimestampMixin, Base):
    __tablename__ = "admin_users"

    name: Mapped[str] = mapped_column(String(100))
    # Stored lower-case so logins are case-insensitive.
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))  # Argon2id
    role: Mapped[AdminRole] = mapped_column(db_enum(AdminRole, "admin_role"))
    status: Mapped[AdminStatus] = mapped_column(
        db_enum(AdminStatus, "admin_status"),
        default=AdminStatus.ACTIVE,
        server_default=AdminStatus.ACTIVE.value,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_created_at", "created_at"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
    )

    admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(100))  # e.g. "user.ban", "provider.update"
    resource_type: Mapped[str] = mapped_column(String(50))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    # Extra context. Must never contain secrets or private user content.
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(String(45))
