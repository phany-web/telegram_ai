"""Builds provider adapters from database rows and reuses them (and their HTTP connections)."""

from __future__ import annotations

import httpx

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.models import AIProvider as ProviderRecord
from app.models.enums import ProviderType
from app.services.ai.base import AIProvider
from app.services.ai.gemini import GeminiProvider
from app.services.ai.openai_compat import OpenAIProvider, OpenRouterProvider
from app.services.ai.types import ProviderAuthError

ADAPTERS: dict[ProviderType, type[GeminiProvider | OpenAIProvider | OpenRouterProvider]] = {
    ProviderType.GEMINI: GeminiProvider,
    ProviderType.OPENAI: OpenAIProvider,
    ProviderType.OPENROUTER: OpenRouterProvider,
}


def build_adapter(
    provider_type: ProviderType,
    api_key: str,
    base_url: str | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AIProvider:
    adapter_cls = ADAPTERS[provider_type]
    return adapter_cls(
        api_key, base_url, timeout=get_settings().ai_request_timeout_seconds, transport=transport
    )


class ProviderRegistry:
    """Caches one adapter per provider row; rebuilt when the key or base URL changes."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._cache: dict[int, tuple[tuple[str | None, str | None], AIProvider]] = {}

    async def get(self, record: ProviderRecord) -> AIProvider:
        if not record.encrypted_api_key:
            raise ProviderAuthError(f"No API key configured for provider '{record.name}'")
        fingerprint = (record.encrypted_api_key, record.base_url)
        cached = self._cache.get(record.id)
        if cached and cached[0] == fingerprint:
            return cached[1]
        if cached:
            await cached[1].aclose()
        adapter = build_adapter(
            record.provider_type,
            decrypt_secret(record.encrypted_api_key),
            record.base_url,
            transport=self._transport,
        )
        self._cache[record.id] = (fingerprint, adapter)
        return adapter

    async def close(self) -> None:
        for _, adapter in self._cache.values():
            await adapter.aclose()
        self._cache.clear()


# Shared instance for the bot and API processes.
registry = ProviderRegistry()
