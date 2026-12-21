"""Key/value system settings editable from the admin dashboard (rate limits, quotas…)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, IdMixin


class SystemSetting(IdMixin, Base):
    __tablename__ = "system_settings"

    setting_key: Mapped[str] = mapped_column(String(100), unique=True)
    setting_value: Mapped[Any] = mapped_column(JSONB)
    description: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
