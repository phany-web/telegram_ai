"""Telegram users and their settings."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin
from app.models.enums import ResponseStyle, UserStatus, db_enum

if TYPE_CHECKING:
    from app.models.ai import AIModel
    from app.models.conversation import Conversation


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64), index=True)
    first_name: Mapped[str | None] = mapped_column(String(128))
    last_name: Mapped[str | None] = mapped_column(String(128))
    language: Mapped[str] = mapped_column(String(8), default="en", server_default="en")
    status: Mapped[UserStatus] = mapped_column(
        db_enum(UserStatus, "user_status"),
        default=UserStatus.ACTIVE,
        server_default=UserStatus.ACTIVE.value,
        index=True,
    )
    ban_reason: Mapped[str | None] = mapped_column(Text)
    last_active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    settings: Mapped[UserSettings | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} telegram_id={self.telegram_id}>"


class UserSettings(IdMixin, TimestampMixin, Base):
    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    default_model_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_models.id", ondelete="SET NULL"), index=True
    )
    language: Mapped[str] = mapped_column(String(8), default="en", server_default="en")
    response_style: Mapped[ResponseStyle] = mapped_column(
        db_enum(ResponseStyle, "response_style"),
        default=ResponseStyle.BALANCED,
        server_default=ResponseStyle.BALANCED.value,
    )
    notification_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Conversation preferences
    save_history: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    context_messages: Mapped[int] = mapped_column(Integer, default=20, server_default="20")

    user: Mapped[User] = relationship(back_populates="settings")
    default_model: Mapped[AIModel | None] = relationship()
