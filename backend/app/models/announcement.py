"""Broadcast announcements and per-user delivery status."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin
from app.models.enums import AnnouncementStatus, AnnouncementTarget, DeliveryStatus, db_enum


class Announcement(IdMixin, TimestampMixin, Base):
    __tablename__ = "announcements"

    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    target_type: Mapped[AnnouncementTarget] = mapped_column(
        db_enum(AnnouncementTarget, "announcement_target"),
        default=AnnouncementTarget.ALL,
        server_default=AnnouncementTarget.ALL.value,
    )
    status: Mapped[AnnouncementStatus] = mapped_column(
        db_enum(AnnouncementStatus, "announcement_status"),
        default=AnnouncementStatus.DRAFT,
        server_default=AnnouncementStatus.DRAFT.value,
        index=True,
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    total_recipients: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sent_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    failed_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    deliveries: Mapped[list[AnnouncementDelivery]] = relationship(
        back_populates="announcement", cascade="all, delete-orphan", passive_deletes=True
    )


class AnnouncementDelivery(IdMixin, TimestampMixin, Base):
    """One row per recipient. For SELECTED announcements the rows also define the recipients."""

    __tablename__ = "announcement_deliveries"
    __table_args__ = (UniqueConstraint("announcement_id", "user_id"),)

    announcement_id: Mapped[int] = mapped_column(
        ForeignKey("announcements.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[DeliveryStatus] = mapped_column(
        db_enum(DeliveryStatus, "delivery_status"),
        default=DeliveryStatus.PENDING,
        server_default=DeliveryStatus.PENDING.value,
        index=True,
    )
    error_message: Mapped[str | None] = mapped_column(String(500))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    announcement: Mapped[Announcement] = relationship(back_populates="deliveries")
