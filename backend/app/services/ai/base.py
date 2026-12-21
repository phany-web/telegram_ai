"""The common interface every AI provider adapter implements.

Not every provider supports every feature. Each adapter declares its `capabilities`, and
methods it doesn't support raise CapabilityNotSupportedError. Callers check capabilities
(and the model's type in the database) before offering a feature.

Usage statistics are not fetched from providers: every request is recorded in the
`usage_logs` table by the AI Router, which is the source for dashboards and quotas.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.models.enums import ProviderType
from app.services.ai.types import (
    Capability,
    CapabilityNotSupportedError,
    ImageRequest,
    ImageResult,
    ModelInfo,
    TextChunk,
    TextRequest,
    TextResult,
    TranscriptionRequest,
    TranscriptionResult,
    TTSRequest,
    TTSResult,
)


class AIProvider(ABC):
    provider_type: ProviderType
    capabilities: frozenset[Capability] = frozenset()

    def supports(self, capability: Capability) -> bool:
        return capability in self.capabilities

    @abstractmethod
    async def generate_text(self, request: TextRequest) -> TextResult: ...

    async def stream_text(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        raise CapabilityNotSupportedError(f"{self.provider_type} does not support streaming")
        yield  # pragma: no cover  (makes this an async generator)

    async def generate_image(self, request: ImageRequest) -> ImageResult:
        raise CapabilityNotSupportedError(f"{self.provider_type} does not support image generation")

    async def transcribe_audio(self, request: TranscriptionRequest) -> TranscriptionResult:
        raise CapabilityNotSupportedError(f"{self.provider_type} does not support transcription")

    async def text_to_speech(self, request: TTSRequest) -> TTSResult:
        raise CapabilityNotSupportedError(f"{self.provider_type} does not support text-to-speech")

    @abstractmethod
    async def list_models(self) -> list[ModelInfo]:
        """Models the configured key can use, straight from the provider's API."""

    async def validate_configuration(self) -> None:
        """Raise a ProviderError if the key or endpoint doesn't work."""
        await self.list_models()

    async def aclose(self) -> None:  # noqa: B027 - optional hook; adapters with connections override it
        """Release network resources."""
