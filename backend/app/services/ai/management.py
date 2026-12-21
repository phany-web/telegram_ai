"""Provider and model administration (used by the CLI now and the admin API in Phase 8)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import encrypt_secret
from app.models import AIModel, AIProvider
from app.models.enums import ModelCategory, ModelType, ProviderStatus, ProviderType
from app.repositories.ai import AIRepository
from app.services.ai.registry import ProviderRegistry
from app.services.ai.types import ModelInfo, ProviderError

DEFAULT_PROVIDER_NAMES = {
    ProviderType.GEMINI: "Google Gemini",
    ProviderType.OPENAI: "OpenAI",
    ProviderType.OPENROUTER: "OpenRouter",
}


class ModelValidationError(ValueError):
    pass


async def save_provider_key(
    db: AsyncSession,
    provider_type: ProviderType,
    api_key: str,
    *,
    name: str | None = None,
    base_url: str | None = None,
) -> AIProvider:
    """Create the provider, or replace its key. The key is stored encrypted, never in plain text."""
    repo = AIRepository(db)
    record = await repo.get_provider_by_type(provider_type)
    if record is None:
        record = AIProvider(
            name=name or DEFAULT_PROVIDER_NAMES[provider_type],
            provider_type=provider_type,
            status=ProviderStatus.DISABLED,
        )
        db.add(record)
    record.encrypted_api_key = encrypt_secret(api_key.strip())
    record.api_key_hint = api_key.strip()[-4:]
    if base_url is not None:
        record.base_url = base_url or None
    await db.flush()
    return record


async def test_provider(db: AsyncSession, record: AIProvider, registry: ProviderRegistry) -> str | None:
    """Check the key against the provider. Returns None on success, or the error message.

    Success makes the provider active; failure marks it as "error" so the router skips it.
    """
    record.last_health_check_at = datetime.now(UTC)
    try:
        adapter = await registry.get(record)
        await adapter.validate_configuration()
    except ProviderError as exc:
        record.status = ProviderStatus.ERROR
        record.last_error = exc.message[:500]
        await db.flush()
        return exc.message
    record.status = ProviderStatus.ACTIVE
    record.last_error = None
    await db.flush()
    return None


async def discover_models(record: AIProvider, registry: ProviderRegistry) -> list[ModelInfo]:
    adapter = await registry.get(record)
    return await adapter.list_models()


async def add_model(
    db: AsyncSession,
    record: AIProvider,
    registry: ProviderRegistry,
    identifier: str,
    *,
    display_name: str | None = None,
    model_type: ModelType | None = None,
    category: ModelCategory = ModelCategory.GENERAL,
    enabled: bool = True,
    make_default: bool = False,
    input_cost_per_million: Decimal | None = None,
    output_cost_per_million: Decimal | None = None,
    sort_order: int = 100,
) -> AIModel:
    """Add a model after confirming the provider actually offers it to this key."""
    available = {m.identifier: m for m in await discover_models(record, registry)}
    info = available.get(identifier)
    if info is None:
        raise ModelValidationError(
            f"'{identifier}' is not offered by {record.name} for this API key. "
            "Use the discover command to see available identifiers."
        )
    resolved_type = model_type or info.suggested_type
    if resolved_type is None:
        raise ModelValidationError(
            f"Cannot tell what kind of model '{identifier}' is; pass the type explicitly."
        )
    model = AIModel(
        provider_id=record.id,
        model_identifier=identifier,
        display_name=display_name or info.display_name,
        model_type=resolved_type,
        category=category,
        capabilities=[],
        is_enabled=enabled,
        max_context_tokens=info.context_window,
        input_cost_per_million=input_cost_per_million
        if input_cost_per_million is not None
        else info.input_cost_per_million,
        output_cost_per_million=output_cost_per_million
        if output_cost_per_million is not None
        else info.output_cost_per_million,
        sort_order=sort_order,
    )
    db.add(model)
    await db.flush()
    if make_default:
        await set_default_model(db, model)
    return model


async def set_default_model(db: AsyncSession, model: AIModel) -> None:
    """Make `model` the default for its type (only one default per type is allowed)."""
    await db.execute(
        update(AIModel)
        .where(AIModel.model_type == model.model_type, AIModel.id != model.id, AIModel.is_default.is_(True))
        .values(is_default=False)
    )
    model.is_default = True
    await db.flush()


async def set_fallback(db: AsyncSession, model: AIModel, fallback: AIModel | None) -> None:
    if fallback is not None:
        if fallback.id == model.id:
            raise ModelValidationError("A model cannot be its own fallback")
        if fallback.model_type != model.model_type:
            raise ModelValidationError("The fallback model must be of the same type")
    model.fallback_model_id = fallback.id if fallback else None
    await db.flush()
