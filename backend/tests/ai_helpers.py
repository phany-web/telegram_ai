"""Fake AI providers and database builders for router / bot tests."""

from __future__ import annotations

import asyncio
from decimal import Decimal

from app.core.security import encrypt_secret, generate_encryption_key
from app.models import AIModel, AIProvider
from app.models.enums import ModelCategory, ModelType, ProviderStatus, ProviderType
from app.services.ai.base import AIProvider as ProviderAdapter
from app.services.ai.types import (
    Capability,
    ImageRequest,
    ImageResult,
    ModelInfo,
    TextRequest,
    TextResult,
    TranscriptionRequest,
    TranscriptionResult,
    TTSRequest,
    TTSResult,
)

TEST_KEY = generate_encryption_key()


class FakeAdapter(ProviderAdapter):
    """Answers from a script: identifier -> list of outcomes (TextResult, exception, or "sleep")."""

    provider_type = ProviderType.GEMINI
    capabilities = frozenset({Capability.TEXT, Capability.IMAGE, Capability.TRANSCRIPTION, Capability.TTS})

    def __init__(self, scripts: dict[str, list] | None = None, models: list[ModelInfo] | None = None):
        self.scripts = scripts or {}
        self.models = models or []
        self.calls: list[object] = []

    async def _next(self, request: object) -> object:
        self.calls.append(request)
        outcome = self.scripts[request.model].pop(0)  # type: ignore[attr-defined]
        if outcome == "sleep":
            await asyncio.sleep(10)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def generate_text(self, request: TextRequest) -> TextResult:
        return await self._next(request)  # type: ignore[return-value]

    async def generate_image(self, request: ImageRequest) -> ImageResult:
        return await self._next(request)  # type: ignore[return-value]

    async def transcribe_audio(self, request: TranscriptionRequest) -> TranscriptionResult:
        return await self._next(request)  # type: ignore[return-value]

    async def text_to_speech(self, request: TTSRequest) -> TTSResult:
        return await self._next(request)  # type: ignore[return-value]

    async def list_models(self) -> list[ModelInfo]:
        return self.models

    @property
    def called_models(self) -> list[str]:
        return [c.model for c in self.calls]


class FakeRegistry:
    """Returns the same fake adapter for every provider row."""

    def __init__(self, adapter: FakeAdapter):
        self.adapter = adapter

    async def get(self, record: AIProvider) -> FakeAdapter:
        return self.adapter

    async def close(self) -> None:
        pass


def ok(text: str = "answer", input_tokens: int = 10, output_tokens: int = 5) -> TextResult:
    return TextResult(text=text, input_tokens=input_tokens, output_tokens=output_tokens)


async def make_provider(
    db, name: str = "Gemini", status: ProviderStatus = ProviderStatus.ACTIVE
) -> AIProvider:
    provider = AIProvider(
        name=name,
        provider_type=ProviderType.GEMINI,
        status=status,
        encrypted_api_key=encrypt_secret("key", key=TEST_KEY),
        api_key_hint="1234",
    )
    db.add(provider)
    await db.flush()
    return provider


async def make_model(
    db,
    provider: AIProvider,
    identifier: str,
    *,
    model_type: ModelType = ModelType.TEXT,
    enabled: bool = True,
    default: bool = False,
    fallback: AIModel | None = None,
    category: ModelCategory = ModelCategory.GENERAL,
    prices: tuple[str, str] | None = None,
    order: int = 100,
) -> AIModel:
    model = AIModel(
        provider_id=provider.id,
        model_identifier=identifier,
        display_name=identifier.title(),
        model_type=model_type,
        category=category,
        is_enabled=enabled,
        is_default=default,
        fallback_model_id=fallback.id if fallback else None,
        input_cost_per_million=Decimal(prices[0]) if prices else None,
        output_cost_per_million=Decimal(prices[1]) if prices else None,
        sort_order=order,
    )
    db.add(model)
    await db.flush()
    return model
