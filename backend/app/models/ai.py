"""AI providers and the models they offer."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin
from app.models.enums import ModelCategory, ModelType, ProviderStatus, ProviderType, db_enum


class AIProvider(IdMixin, TimestampMixin, Base):
    __tablename__ = "ai_providers"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    provider_type: Mapped[ProviderType] = mapped_column(db_enum(ProviderType, "provider_type"), index=True)
    # Fernet ciphertext. Never returned to the frontend.
    encrypted_api_key: Mapped[str | None] = mapped_column(Text)
    # Last 4 characters of the key, so admins can tell keys apart without decrypting.
    api_key_hint: Mapped[str | None] = mapped_column(String(16))
    base_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[ProviderStatus] = mapped_column(
        db_enum(ProviderStatus, "provider_status"),
        default=ProviderStatus.DISABLED,
        server_default=ProviderStatus.DISABLED.value,
        index=True,
    )
    priority: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    last_health_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)

    models: Mapped[list[AIModel]] = relationship(
        back_populates="provider",
        cascade="all, delete-orphan",
        passive_deletes=True,
        foreign_keys="AIModel.provider_id",
    )


class AIModel(IdMixin, TimestampMixin, Base):
    __tablename__ = "ai_models"
    __table_args__ = (
        UniqueConstraint("provider_id", "model_identifier"),
        # At most one default model per model type (one default text model, one default image model…).
        Index(
            "uq_ai_models_default_per_type",
            "model_type",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    provider_id: Mapped[int] = mapped_column(ForeignKey("ai_providers.id", ondelete="CASCADE"), index=True)
    # The identifier the provider's API expects. Validated against the provider's model list.
    model_identifier: Mapped[str] = mapped_column(String(200))
    display_name: Mapped[str] = mapped_column(String(200))
    model_type: Mapped[ModelType] = mapped_column(db_enum(ModelType, "model_type"), index=True)
    category: Mapped[ModelCategory] = mapped_column(
        db_enum(ModelCategory, "model_category"),
        default=ModelCategory.GENERAL,
        server_default=ModelCategory.GENERAL.value,
    )
    # e.g. ["vision", "streaming", "long_context"]
    capabilities: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", index=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    fallback_model_id: Mapped[int | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"))
    # Prices in USD per 1M tokens, used only for internal cost estimation.
    input_cost_per_million: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    output_cost_per_million: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    max_context_tokens: Mapped[int | None] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, default=100, server_default="100")

    provider: Mapped[AIProvider] = relationship(back_populates="models", foreign_keys=[provider_id])
    fallback_model: Mapped[AIModel | None] = relationship(remote_side="AIModel.id")
