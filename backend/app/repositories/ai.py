"""Database access for AI providers and models."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import AIModel, AIProvider, UserSettings
from app.models.enums import ModelType, ProviderStatus, ProviderType


class AIRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # --- providers ---------------------------------------------------------
    async def list_providers(self) -> list[AIProvider]:
        return list(
            await self.session.scalars(select(AIProvider).order_by(AIProvider.priority, AIProvider.id))
        )

    async def get_provider_by_name(self, name: str) -> AIProvider | None:
        return await self.session.scalar(select(AIProvider).where(AIProvider.name.ilike(name)))

    async def get_provider_by_type(self, provider_type: ProviderType) -> AIProvider | None:
        return await self.session.scalar(
            select(AIProvider).where(AIProvider.provider_type == provider_type).order_by(AIProvider.id)
        )

    # --- models -------------------------------------------------------------
    async def get_model(self, model_id: int) -> AIModel | None:
        return await self.session.get(AIModel, model_id, options=[selectinload(AIModel.provider)])

    async def get_default_model(self, model_type: ModelType) -> AIModel | None:
        return await self.session.scalar(
            select(AIModel)
            .options(selectinload(AIModel.provider))
            .where(AIModel.model_type == model_type, AIModel.is_default.is_(True))
        )

    async def list_models(self) -> list[AIModel]:
        return list(
            await self.session.scalars(
                select(AIModel)
                .options(selectinload(AIModel.provider))
                .order_by(AIModel.model_type, AIModel.sort_order, AIModel.display_name)
            )
        )

    async def list_usable_models(self, model_type: ModelType) -> list[AIModel]:
        """Models users can pick: enabled, of this type, and from an active provider."""
        return list(
            await self.session.scalars(
                select(AIModel)
                .join(AIModel.provider)
                .options(selectinload(AIModel.provider))
                .where(
                    AIModel.model_type == model_type,
                    AIModel.is_enabled.is_(True),
                    AIProvider.status == ProviderStatus.ACTIVE,
                )
                .order_by(AIModel.sort_order, AIModel.display_name)
            )
        )

    async def get_user_default_model_id(self, user_id: int) -> int | None:
        return await self.session.scalar(
            select(UserSettings.default_model_id).where(UserSettings.user_id == user_id)
        )

    async def set_user_default_model(self, user_id: int, model_id: int | None) -> None:
        settings = await self.session.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
        if settings is None:
            settings = UserSettings(user_id=user_id)
            self.session.add(settings)
        settings.default_model_id = model_id
        await self.session.flush()


def is_usable(model: AIModel | None, model_type: ModelType) -> bool:
    return (
        model is not None
        and model.is_enabled
        and model.model_type == model_type
        and model.provider is not None
        and model.provider.status == ProviderStatus.ACTIVE
    )
