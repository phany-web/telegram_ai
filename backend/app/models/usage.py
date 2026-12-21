"""Usage tracking: one row per AI request, used for analytics, cost estimates and abuse detection."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, CreatedAtMixin, IdMixin
from app.models.enums import RequestStatus, RequestType, db_enum


class UsageLog(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "usage_logs"
    __table_args__ = (
        Index("ix_usage_logs_created_at", "created_at"),
        Index("ix_usage_logs_user_id_created_at", "user_id", "created_at"),
        Index("ix_usage_logs_provider_id_created_at", "provider_id", "created_at"),
        Index("ix_usage_logs_model_id_created_at", "model_id", "created_at"),
    )

    # SET NULL so aggregate statistics survive when a user deletes their data.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("ai_providers.id", ondelete="SET NULL"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"))
    request_type: Mapped[RequestType] = mapped_column(db_enum(RequestType, "request_type"), index=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal(0), server_default="0")
    response_time_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[RequestStatus] = mapped_column(db_enum(RequestStatus, "request_status"), index=True)
    error_code: Mapped[str | None] = mapped_column(String(100))
